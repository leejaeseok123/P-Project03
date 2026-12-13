"""Offline grouped CV with inner threshold calibration and a reserved test set.

Uses the frozen numeric feature cache, never visits URLs or reads HTML. The
previously inspected test set remains a descriptive chronological diagnostic,
not a newly independent benchmark. No serving model is modified.
"""
import argparse
import gc
import hashlib
import importlib.metadata
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold
from xgboost import XGBClassifier

from .train_normalization import choose_threshold, digest, grouped_metrics, metrics
from .train_recent_urls import partition, split_description

ROOT = Path(__file__).resolve().parents[2]
METRICS = ("f1", "recall", "fpr", "precision", "accuracy", "roc_auc")


def connected_groups(frame):
    """Keep transitive domain / page-hash / canonical-URL links together."""
    if frame["domain"].isna().any() or frame["domain"].eq("").any():
        raise ValueError("Missing domain grouping metadata")
    domains, names = pd.factorize(frame["domain"], sort=True)
    parent = np.arange(len(names), dtype=np.int64)
    size = np.ones(len(names), dtype=np.int64)

    def find(node):
        while node != parent[node]:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for column in ("page_hash", "key"):
        seen = {}
        for domain, value in zip(domains, frame[column]):
            if value is None or pd.isna(value) or value == "" or value == b"":
                continue
            previous = seen.setdefault(value, int(domain))
            left, right = find(int(domain)), find(previous)
            if left != right:
                if size[left] < size[right]:
                    left, right = right, left
                parent[right] = left
                size[left] += size[right]
    roots = np.array([find(int(domain)) for domain in domains], dtype=np.int64)
    return pd.factorize(roots, sort=True)[0]


def assert_disjoint(frame, *parts):
    for first in range(len(parts)):
        for second in range(first + 1, len(parts)):
            for column in ("domain", "page_hash", "key"):
                left = set(frame.iloc[parts[first]][column].dropna()) - {"", b""}
                right = set(frame.iloc[parts[second]][column].dropna()) - {"", b""}
                if left & right:
                    raise ValueError(f"{column} leakage between partitions {first}/{second}")


def inner_split(frame, groups, pool, seed):
    """Only the outer training pool is eligible for fitting/calibration."""
    pool = np.asarray(pool, dtype=np.int64)
    fit, calibration = next(GroupShuffleSplit(n_splits=1, test_size=.2, random_state=seed).split(
        np.zeros(len(pool)), groups=groups[pool]))
    fit, calibration = pool[fit], pool[calibration]
    assert_disjoint(frame, fit, calibration)
    expected = set(frame.iloc[pool]["source"].unique())
    for name, indices in (("fit", fit), ("calibration", calibration)):
        part = frame.iloc[indices]
        if set(part["source"].unique()) != expected:
            raise ValueError(f"{name} missing a source")
        if any(set(part.loc[part["source"].eq(source), "label"]) != {0, 1} for source in expected):
            raise ValueError(f"{name} missing a source/label cell")
    return fit, calibration


def fit_weights(frame):
    cells = frame.groupby(["source", "label"], observed=True)
    return len(frame) / (cells.ngroups * cells["label"].transform("size").to_numpy())


def cohort(frame, indices):
    part = frame.iloc[indices]
    return {"rows": len(part), "domains": int(part["domain"].nunique()),
            "source_labels": [{"source": str(source), "label": int(label), "n": int(n)}
                              for (source, label), n in part.groupby(["source", "label"], observed=True).size().items()]}


def fit_and_score(frame, features, groups, pool, evaluation, parameters, seed, factory=XGBClassifier):
    fit, calibration = inner_split(frame, groups, pool, seed)
    assert_disjoint(frame, fit, calibration, evaluation)
    model = factory(**parameters)
    model.fit(features.iloc[fit], frame.iloc[fit]["label"], sample_weight=fit_weights(frame.iloc[fit]))
    scores = model.predict_proba(features.iloc[calibration])[:, 1].astype(np.float64)
    cutoff = choose_threshold(frame.iloc[calibration]["label"], scores, frame.iloc[calibration]["source"])
    calibration_metrics = grouped_metrics(frame.iloc[calibration], scores, cutoff)
    if any(row["fpr"] > .05 + 1e-12 for row in calibration_metrics["by_source"].values()):
        raise ValueError("Inner calibration FPR budget violated")
    # Evaluation labels are accessed for scoring only after the cutoff is frozen.
    scores = model.predict_proba(features.iloc[evaluation])[:, 1].astype(np.float64)
    result = {"threshold": cutoff, "fit": cohort(frame, fit), "calibration": cohort(frame, calibration),
              "evaluation": cohort(frame, evaluation), "calibration_metrics": calibration_metrics,
              "metrics": grouped_metrics(frame.iloc[evaluation], scores, cutoff),
              "inner_split_seed": seed, "group_leakage": False}
    return model, result, scores, fit, calibration


def summarize(folds):
    def values(rows):
        return {key: {"mean": float(np.mean([r[key] for r in rows])),
                      "std": float(np.std([r[key] for r in rows], ddof=1))}
                for key in METRICS}
    return {"fold_mean_std": values([fold["metrics"] for fold in folds]),
            "by_source": {source: values([fold["metrics"]["by_source"][source] for fold in folds])
                          for source in folds[0]["metrics"]["by_source"]},
            "std_definition": "Sample standard deviation across 5 folds (ddof=1), not a confidence interval"}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "data/url_html/enhanced_feature_cache")
    parser.add_argument("--artifacts", type=Path, default=ROOT / "data/url_html/group_cv_20261209")
    parser.add_argument("--output", type=Path, default=ROOT / "models/url/evaluation/group_cv_20261209.json")
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    if args.output.exists() and not args.plan_only:
        raise FileExistsError("Use a new output path; do not overwrite an earlier experiment")
    started = time.perf_counter()
    print("Verifying frozen feature cache and reconstructing original cohorts", flush=True)
    cache = json.loads((args.cache / "manifest.json").read_text(encoding="utf-8"))
    previous_path = ROOT / "models/url/evaluation/enhanced_features.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8"))
    if cache != previous["cache"]:
        raise ValueError("Feature cache manifest differs from the frozen experiment")
    for filename, key in (("features.npz", "features_sha256"), ("metadata.parquet", "metadata_sha256")):
        if digest(args.cache / filename) != cache[key]:
            raise ValueError("Feature cache checksum mismatch")
    raw = pd.read_parquet(args.cache / "metadata.parquet")
    frame, drops = partition(raw, ROOT / "data/url_html/phreshphish/eval.jsonl")
    if split_description(frame) != previous["splits"]:
        raise ValueError("Frozen cohorts changed")
    feature_rows = frame.index.to_numpy()
    frame = frame.reset_index(drop=True)
    frame["domain"] = frame["domain"].astype("category")
    del raw
    groups = connected_groups(frame)
    print(f"Grouped {len(frame):,} rows by domain/page/URL identity", flush=True)
    test = np.flatnonzero(frame["split"].eq("test"))
    development = np.flatnonzero(frame["split"].isin(["train", "val"]))
    reserved = set(groups[test])
    eligible = development[~np.isin(groups[development], list(reserved))]
    assert_disjoint(frame, eligible, test)
    # Stratify by source AND label; huge related groups can still cause imbalance.
    joint = frame["source"].astype(str) + ":" + frame["label"].astype(str)
    frozen_plan = None
    plan_path = args.artifacts / "plan.json"
    if plan_path.exists() and not args.plan_only:
        frozen_plan = json.loads(plan_path.read_text(encoding="utf-8"))
        assignment_path = args.artifacts / "fold_assignment.npz"
        if frozen_plan["frozen_cache"] != cache or digest(assignment_path) != frozen_plan["fold_assignment_sha256"]:
            raise ValueError("Frozen planning inputs changed")
        with np.load(assignment_path, allow_pickle=False) as saved:
            np.testing.assert_array_equal(saved["original_cache_rows"], feature_rows)
            np.testing.assert_array_equal(saved["component_groups"], groups)
            np.testing.assert_array_equal(saved["frozen_test_rows"], test)
            frozen_assignment = saved["outer_fold"]
        pairs = [(np.flatnonzero(frozen_assignment[eligible] != number),
                  np.flatnonzero(frozen_assignment[eligible] == number)) for number in range(1, 6)]
        print("Reusing the pre-fit, checksum-verified 5-fold assignment", flush=True)
    else:
        splitter = StratifiedGroupKFold(n_splits=5, shuffle=False)
        pairs = splitter.split(np.zeros(len(eligible)), joint.iloc[eligible], groups[eligible])
    plan = []
    for number, (train, evaluate) in enumerate(pairs, 1):
        pool, evaluation = eligible[train], eligible[evaluate]
        fit, calibration = inner_split(frame, groups, pool, seed=4200 + number)
        assert_disjoint(frame, fit, calibration, evaluation, test)
        plan.append((pool, evaluation))
    coverage = np.concatenate([evaluate for _, evaluate in plan])
    if len(np.unique(coverage)) != len(eligible) or set(coverage) != set(eligible):
        raise ValueError("Each development row must be evaluated exactly once")
    args.artifacts.mkdir(parents=True, exist_ok=True)
    assignment = np.full(len(frame), -1, dtype=np.int8)
    for number, (_, evaluate) in enumerate(plan, 1):
        assignment[evaluate] = number
    np.savez_compressed(args.artifacts / "fold_assignment.npz", original_cache_rows=feature_rows,
                        component_groups=groups, outer_fold=assignment, frozen_test_rows=test)
    parameters = dict(previous["methods"]["enhanced_rank_deep"]["parameters"])
    parameters["n_jobs"] = 2
    source_files = [Path(__file__), Path(__file__).with_name("train_recent_urls.py"),
                    Path(__file__).with_name("train_normalization.py")]
    report = {"status": "planned", "experiment": "5-fold grouped CV with inner grouped threshold calibration",
              "model": "enhanced_rank_deep", "parameters": parameters, "features": cache["identity"]["columns"],
              "model_seed": parameters["random_state"], "outer_split": "StratifiedGroupKFold(5, shuffle=False); joint source/label strata",
              "inner_split": "GroupShuffleSplit(20% groups), seed 4200+fold; final seed 4300",
              "grouping": "Connected components of registered domain, non-null page SHA256 and canonical URL SHA256",
              "development": cohort(frame, eligible), "reserved_test": cohort(frame, test),
              "development_rows_purged_for_test_component_overlap": len(development)-len(eligible),
              "largest_development_group_rows": int(pd.Series(groups[eligible]).value_counts().max()),
              "frozen_cache": cache, "previous_report_sha256": digest(previous_path),
              "fold_assignment_sha256": digest(args.artifacts / "fold_assignment.npz"),
              "pre_fit_plan_code_sha256": frozen_plan["code_sha256"] if frozen_plan else None,
              "code_sha256": {path.name: digest(path) for path in source_files},
              "package_versions": {name: importlib.metadata.version(name) for name in
                                   ("xgboost", "scikit-learn", "pandas", "numpy", "pyarrow")},
              "threshold_policy": "Minimum inner-calibration cutoff satisfying <=5% benign FPR in EACH source; no outer/test tuning",
              "folds": [], "limitations": [
                  "Features and model architecture were selected in earlier experiments on already studied public data; CV is a retrospective robustness check.",
                  "The reserved test set was inspected previously; it is not a newly untouched independent benchmark.",
                  "Random/grouped CV within development is not a forward-in-time deployment simulation; reserved PhreshPhish dates remain later.",
                  "A single estimator seed (42) is fixed across folds; fold variability is not a multi-seed variability estimate.",
                  "The 2019 Tranco snapshot and existing feature cache are unchanged; no target URLs or HTML are accessed.",
                  "The <=5% FPR constraint is calibrated on inner data only; outer/test FPR can exceed it.",
                  "Korean records are too small and imbalanced for deployment claims. Scores are not calibrated probabilities.",
                  "No app/GPU serving model is replaced by this experiment."]}
    print(json.dumps({"plan": {k: report[k] for k in ("development", "reserved_test", "largest_development_group_rows")}}, ensure_ascii=True), flush=True)
    if args.plan_only:
        write_json(args.artifacts / "plan.json", report)
        return
    with np.load(args.cache / "features.npz", allow_pickle=False) as saved:
        array = saved["features"]
    features = pd.DataFrame(array[feature_rows], columns=report["features"])
    del array
    oof_scores = np.full(len(frame), np.nan, dtype=np.float64)
    oof_cutoffs = np.full(len(frame), np.nan, dtype=np.float64)
    report["status"] = "running"
    write_json(args.output, report)
    for number, (pool, evaluation) in enumerate(plan, 1):
        began = time.perf_counter()
        print(f"FOLD {number}/5: fitting 500 trees on grouped development only", flush=True)
        model, row, scores, fit, calibration = fit_and_score(frame, features, groups, pool, evaluation,
                                                           parameters, seed=4200+number)
        artifact = args.artifacts / f"fold_{number}.json"
        model.save_model(artifact)
        oof_scores[evaluation], oof_cutoffs[evaluation] = scores, row["threshold"]
        row.update(fold=number, elapsed_seconds=time.perf_counter()-began, model_sha256=digest(artifact))
        np.savez_compressed(args.artifacts / f"fold_{number}_predictions.npz", evaluation_rows=evaluation,
                            scores=scores, threshold=row["threshold"], fit_rows=fit, calibration_rows=calibration)
        report["folds"].append(row)
        write_json(args.output, report)
        print(json.dumps({"fold":number,"threshold":row["threshold"],"metrics":row["metrics"],"seconds":row["elapsed_seconds"]}),flush=True)
        del model, scores
        gc.collect()
    report["summary"] = summarize(report["folds"])
    report["oof_pooled"] = metrics(frame.iloc[eligible]["label"], oof_scores[eligible], oof_cutoffs[eligible])
    report["oof_pooled_note"] = "Aggregate confusion counts at each row's fold-specific cutoff; not the arithmetic mean of fold metrics"
    np.savez_compressed(args.artifacts / "oof_predictions.npz", scores=oof_scores[eligible],
                        thresholds=oof_cutoffs[eligible], development_rows=eligible)
    write_json(args.output, report)
    print("CV COMPLETE. Fitting a separate final experimental candidate before reserved-test scoring.", flush=True)
    model, final, _, _, _ = fit_and_score(frame, features, groups, eligible, test, parameters, seed=4300)
    candidate = args.artifacts / "candidate_not_deployed.json"
    model.save_model(candidate)
    final["model_sha256"] = digest(candidate)
    final["scope"] = "Previously studied reserved test, descriptive only; final candidate fits 80% development and calibrates on 20% groups"
    report["reserved_test_diagnostic"] = final
    report["status"] = "completed"
    report["elapsed_seconds"] = time.perf_counter()-started
    if report["code_sha256"] != {path.name:digest(path) for path in source_files}:
        raise ValueError("Experiment code changed during execution")
    write_json(args.output, report)
    print(json.dumps({"report":str(args.output),"summary":report["summary"],"reserved_test":final["metrics"]},ensure_ascii=True),flush=True)


if __name__ == "__main__":
    main()
