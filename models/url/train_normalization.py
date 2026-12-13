"""Offline normalization experiment, using the original archived domain splits.

Never fetches target URLs, opens HTML or executes code contained in the ZIP.
Selection is frozen before test prediction: maximize validation phishing recall
subject to <=5% benign FPR within EACH original data source. External metadata
was previously inspected and is reported only as a diagnostic.
"""

import argparse
from collections import Counter
import hashlib
import importlib.metadata
import io
import json
from pathlib import Path
import platform
import time
import zipfile

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score, roc_auc_score
from xgboost import XGBClassifier

from .predict_url_v2 import FEATURES, THRESHOLD, model as baseline
from .url_features_v2 import extractor
from .url_features_v3 import FEATURES_STRUCTURAL, PREPROCESSING_VERSION, extract_features_v3

ROOT = Path(__file__).resolve().parents[2]
VARIANTS = ("canonical_scheme_aware", "canonical_structural")
FPR_LIMIT = 0.05
PARAMETERS = dict(n_estimators=300, max_depth=5, learning_rate=0.05, subsample=0.8,
                  colsample_bytree=0.8, eval_metric="logloss", objective="binary:logistic",
                  tree_method="hist", random_state=42, n_jobs=2)


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def metrics(labels, scores, threshold):
    labels, scores = np.asarray(labels), np.asarray(scores, dtype=np.float64)
    predicted = scores >= threshold
    tn, fp, fn, tp = map(int, confusion_matrix(labels, predicted, labels=[0, 1]).ravel())
    def ratio(a, b):
        return a / b if b else None
    return {"samples": len(labels), "tn": tn, "fp": fp, "fn": fn, "tp": tp,
            "accuracy": ratio(tp + tn, len(labels)), "precision": ratio(tp, tp + fp),
            "recall": ratio(tp, tp + fn), "fpr": ratio(fp, fp + tn),
            "f1": float(f1_score(labels, predicted, zero_division=0)),
            "roc_auc": float(roc_auc_score(labels, scores)) if len(np.unique(labels)) == 2 else None}


def choose_threshold(labels, scores, sources):
    """Smallest threshold meeting each source's FPR budget, including ties."""
    cutoffs = []
    labels, scores, sources = map(np.asarray, (labels, scores, sources))
    for source in sorted(set(sources)):
        benign = np.sort(scores[(labels == 0) & (sources == source)].astype(np.float64))
        if not len(benign):
            raise ValueError(f"Validation has no benign examples from {source}")
        allowed = int(np.floor(FPR_LIMIT * len(benign)))
        cutoffs.append(float(np.nextafter(benign[-1 - allowed], np.inf)))
    return max(cutoffs)


def grouped_metrics(frame, scores, threshold):
    result = metrics(frame["label"], scores, threshold)
    result["by_source"] = {}
    for source in sorted(frame["source"].unique()):
        mask = frame["source"].eq(source).to_numpy()
        result["by_source"][source] = metrics(frame.loc[mask, "label"], scores[mask], threshold)
    return result


def load_splits(archive):
    splits, matrices, domains, provenance = {}, {}, {}, {}
    with zipfile.ZipFile(archive) as zipped:
        for name in ("train", "val", "test"):
            print(f"Canonicalizing {name} URLs", flush=True)
            members = [f"url detection/data/processed/v2_{name}{suffix}.csv" for suffix in ("", "_urls")]
            raw = [zipped.read(member) for member in members]
            saved, urls = (pd.read_csv(io.BytesIO(value)) for value in raw)
            assert len(saved) == len(urls)
            assert saved["label"].equals(urls["label"])
            assert saved["source"].equals(urls["source"])
            assert set(saved["label"]) == {0, 1}
            aware, structural, kept, rejected = [], [], [], Counter()
            for index, row in enumerate(urls.itertuples(index=False)):
                try:
                    a = extract_features_v3(row.url)
                    s = extract_features_v3(row.url, structural_only=True)
                except (ValueError, UnicodeError):
                    rejected[f"{row.source}:label_{row.label}"] += 1
                    continue
                aware.append(a)
                structural.append(s)
                kept.append(index)
            splits[name] = saved.iloc[kept].reset_index(drop=True)
            matrices[name] = {"baseline": splits[name][FEATURES],
                              VARIANTS[0]: pd.DataFrame(aware, columns=FEATURES),
                              VARIANTS[1]: pd.DataFrame(structural, columns=FEATURES_STRUCTURAL)}
            domains[name] = set(urls["domain_group"])
            provenance[name] = {"original_samples": len(saved), "paired_samples": len(kept),
                                "exclusions_by_source_label": dict(rejected),
                                "member_sha256": {member: hashlib.sha256(value).hexdigest()
                                                  for member, value in zip(members, raw)}}
    for first, second in (("train", "val"), ("train", "test"), ("val", "test")):
        if domains[first] & domains[second]:
            raise ValueError("Original domain split is not disjoint")
    return splits, matrices, domains, provenance


def external_diagnostic(dataset, known_domains, predictors):
    """Metadata only; deliberately ignore every html_path field."""
    records = [json.loads(line) for line in dataset.read_text(encoding="utf-8").splitlines() if line.strip()]
    kept, aware, structural, base_features = [], [], [], []
    from .url_features_v2 import extract_features_v2
    from urllib.parse import urlsplit
    for row in records:
        url = row["url"]
        host = urlsplit(url if "://" in url else "https://" + url).hostname or ""
        ext = extractor(host)
        domain = ".".join(v for v in (ext.domain, ext.suffix) if v) if ext.suffix else host
        if domain in known_domains:
            continue
        try:
            a, s = extract_features_v3(url), extract_features_v3(url, structural_only=True)
            b = extract_features_v2(url)
        except (ValueError, UnicodeError):
            continue
        kept.append(row["label"])
        aware.append(a)
        structural.append(s)
        base_features.append(b)
    inputs = {"baseline_original": pd.DataFrame(base_features, columns=FEATURES),
              "baseline_calibrated": pd.DataFrame(base_features, columns=FEATURES),
              VARIANTS[0]: pd.DataFrame(aware, columns=FEATURES),
              VARIANTS[1]: pd.DataFrame(structural, columns=FEATURES_STRUCTURAL)}
    return {"scope": "Previously inspected external sample; diagnostic only; no HTML or network",
            "input_sha256": digest(dataset), "original_samples": len(records), "paired_samples": len(kept),
            "methods": {name: metrics(kept, model.predict_proba(inputs[name])[:, 1], threshold)
                        for name, (model, threshold) in predictors.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "models/url/evaluation/normalization_experiment.json")
    parser.add_argument("--artifacts", type=Path, default=ROOT / "data/url_html/normalization_experiment")
    parser.add_argument("--external-metadata", type=Path)
    args = parser.parse_args()
    started = time.perf_counter()
    audit = json.loads((ROOT / "models/url/evaluation/v2_training_archive_audit.json").read_text(encoding="utf-8"))
    archive_hash = digest(args.archive)
    if archive_hash != audit["archive_sha256"]:
        raise ValueError("Training archive differs from the audited original")
    code_paths = [Path(__file__), Path(__file__).with_name("url_features_v3.py"),
                  Path(__file__).with_name("url_features_v2.py"), Path(__file__).with_name("predict_url_v2.py"),
                  Path(__file__).parent / "models/v2/V2_A_All.json", Path(__file__).parent / "models/v2/V2_A_All_config.json"]
    frozen_hashes = {str(path.relative_to(ROOT)): digest(path) for path in code_paths}
    splits, matrices, domains, provenance = load_splits(args.archive)
    args.artifacts.mkdir(parents=True, exist_ok=True)
    report = {"preprocessing_version": PREPROCESSING_VERSION, "archive_sha256": archive_hash,
              "code_and_baseline_sha256": frozen_hashes, "data": provenance, "parameters": PARAMETERS,
              "selection_policy": {"max_benign_fpr_per_validation_source": FPR_LIMIT,
                                   "objective": "maximize validation recall; tie-break lower pooled FPR, higher F1, name",
                                   "test_used_for_selection": False, "external_used_for_selection": False},
              "package_versions": {name: importlib.metadata.version(name) for name in
                                   ("xgboost", "scikit-learn", "numpy", "pandas", "tldextract")},
              "python_version": platform.python_version(), "methods": {}}
    val = splits["val"]
    baseline_val_scores = baseline.predict_proba(matrices["val"]["baseline"])[:, 1]
    predictors = {"baseline_original": (baseline, THRESHOLD),
                  "baseline_calibrated": (baseline, choose_threshold(val["label"], baseline_val_scores, val["source"]))}
    for name in VARIANTS:
        print(f"Training {name}", flush=True)
        fitted = XGBClassifier(**PARAMETERS).fit(matrices["train"][name], splits["train"]["label"])
        scores = fitted.predict_proba(matrices["val"][name])[:, 1]
        threshold = choose_threshold(val["label"], scores, val["source"])
        predictors[name] = fitted, threshold
        artifact = args.artifacts / f"{name}.json"
        fitted.save_model(artifact)
        config = {"preprocessing_version": PREPROCESSING_VERSION, "structural_only": name == VARIANTS[1],
                  "features": FEATURES_STRUCTURAL if name == VARIANTS[1] else FEATURES,
                  "threshold": threshold, "positive_label": 1, "status": "experimental_not_deployed"}
        artifact.with_name(name + "_config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    # Freeze selection using validation alone, BEFORE any test predictions.
    for name, (fitted, threshold) in predictors.items():
        key = "baseline" if name.startswith("baseline") else name
        values = fitted.predict_proba(matrices["val"][key])[:, 1]
        report["methods"][name] = {"threshold": threshold, "validation": grouped_metrics(val, values, threshold)}
    contenders = ["baseline_calibrated", *VARIANTS]
    for name in contenders:
        assert all(value["fpr"] <= FPR_LIMIT + 1e-12 for value in report["methods"][name]["validation"]["by_source"].values())
    chosen = sorted(contenders, key=lambda name: (-report["methods"][name]["validation"]["recall"],
                    report["methods"][name]["validation"]["fpr"], -report["methods"][name]["validation"]["f1"], name))[0]
    report["validation_selected_method"] = chosen
    print(f"Validation selection frozen: {chosen}; now evaluating original held-out test", flush=True)
    test = splits["test"]
    for name, (fitted, threshold) in predictors.items():
        key = "baseline" if name.startswith("baseline") else name
        report["methods"][name]["test"] = grouped_metrics(test, fitted.predict_proba(matrices["test"][key])[:, 1], threshold)
    if args.external_metadata:
        report["external_diagnostic"] = external_diagnostic(args.external_metadata, domains["train"] | domains["val"], predictors)
    report["root_url_pairs"] = {}
    for name in VARIANTS:
        urls = [scheme + host + suffix for host in ("www.google.com", "www.naver.com", "example.com")
                for suffix in ("", "/") for scheme in ("https://", "")]
        features = FEATURES_STRUCTURAL if name == VARIANTS[1] else FEATURES
        matrix = pd.DataFrame([extract_features_v3(url, structural_only=name == VARIANTS[1]) for url in urls], columns=features)
        scores = predictors[name][0].predict_proba(matrix)[:, 1]
        report["root_url_pairs"][name] = [{"url": url, "score": float(score)} for url, score in zip(urls, scores)]
        for offset in range(0, len(urls), 4):
            assert len(set(map(float, scores[offset:offset + 4]))) == 1
        artifact = args.artifacts / f"{name}.json"
        # Prove saved-model inference reproduces in-memory inference.
        reloaded = XGBClassifier()
        reloaded.load_model(artifact)
        np.testing.assert_array_equal(scores, reloaded.predict_proba(matrix)[:, 1])
        report["methods"][name]["artifact_sha256"] = digest(artifact)
    assert frozen_hashes == {str(path.relative_to(ROOT)): digest(path) for path in code_paths}
    report["elapsed_seconds"] = time.perf_counter() - started
    report["deployment_status"] = "not_deployed"
    report["limitations"] = ["Original source labels/domain groups retained; no new target traffic or HTML.",
                              "Original held-out test has been evaluated before; this run is an experiment, not an untouched final benchmark.",
                              "External metadata is already inspected. It cannot support unbiased model selection or deployment claims.",
                              "A validation win does not establish transfer to new sources or Korean production traffic.",
                              "HTML escalation rules cannot reduce existing URL false positives.",
                              "Classifier outputs are scores, not calibrated phishing probabilities."]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(args.output), "selected": chosen,
                      "test": {name: row["test"] for name, row in report["methods"].items()},
                      "external": report.get("external_diagnostic")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
