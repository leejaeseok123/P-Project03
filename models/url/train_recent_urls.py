"""Offline, source-balanced retraining with metadata-only PhreshPhish records.

Keeps the original archive's domain partitions, excludes original development
domains and the inspected 2,000-row sample domains from the new test cohort,
then splits additional development domains with seed 42. No network or HTML.
"""

import argparse
from collections import Counter
import hashlib
import importlib.metadata
import io
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit
import zipfile

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit
from xgboost import XGBClassifier

from .predict_url_v2 import model as baseline, FEATURES, THRESHOLD
from .train_normalization import PARAMETERS, choose_threshold, digest, grouped_metrics, metrics
from .url_features_v2 import extract_features_v2, extractor
from .url_features_v3 import canonicalize_url, extract_features_v3, FEATURES_STRUCTURAL, PREPROCESSING_VERSION

ROOT = Path(__file__).resolve().parents[2]
VARIANTS = ("recent_canonical", "recent_structural")


def domain_of(canonical):
    host = urlsplit(canonical).hostname or ""
    parts = extractor(host)
    return sys.intern(".".join(v for v in (parts.domain, parts.suffix) if v) if parts.suffix else host)


def structural_matrix(aware):
    """Exactly match extract_features_v3(..., structural_only=True)."""
    result = aware.loc[:, FEATURES_STRUCTURAL].copy()
    prefix = 7 + aware["IsHTTPS"]
    result["URLLength"] -= prefix
    result["NoOfLettersInURL"] -= prefix - 3
    result["DigitRatioInURL"] = result["NoOfDigitsInURL"] / result["URLLength"].clip(lower=1)
    return result


def load_features(archive, directory, manifest):
    audit = json.loads((ROOT / "models/url/evaluation/v2_training_archive_audit.json").read_text(encoding="utf-8"))
    if digest(archive) != audit["archive_sha256"]:
        raise ValueError("Archive differs from the audited original")
    capacity = sum(v["samples"] for v in audit["splits"].values()) + sum(v["rows"] for v in manifest["shards"])
    raw = np.empty((capacity, len(FEATURES)), dtype=np.float32)
    aware = np.empty_like(raw)
    records, excluded = [], Counter()
    def add(url, label, source, origin, date=None, lang=None, page_hash=None, saved=None):
        try:
            normalized = canonicalize_url(url)
            features = extract_features_v3(url)
            original = saved if saved is not None else extract_features_v2(url)
        except (ValueError, UnicodeError, TypeError):
            excluded[f"{origin}:label_{label}"] += 1
            return
        index = len(records)
        raw[index] = [original[key] for key in FEATURES]
        aware[index] = [features[key] for key in FEATURES]
        records.append({"label": int(label), "source": source, "origin": origin,
                        "domain": domain_of(normalized), "key": hashlib.sha256(normalized.encode()).digest(),
                        "date": sys.intern(str(date)) if date else None,
                        "lang": sys.intern(str(lang)) if lang else None, "page_hash": page_hash})
    with zipfile.ZipFile(archive) as zipped:
        for split in ("train", "val", "test"):
            frame = pd.read_csv(io.BytesIO(zipped.read(f"url detection/data/processed/v2_{split}.csv")))
            urls = pd.read_csv(io.BytesIO(zipped.read(f"url detection/data/processed/v2_{split}_urls.csv")))
            assert frame["label"].equals(urls["label"]) and frame["source"].equals(urls["source"])
            for row, saved in zip(urls.itertuples(index=False), frame.to_dict("records")):
                add(row.url, row.label, row.source, f"old_{split}", saved=saved)
            print(f"Encoded original {split}: {len(records):,} total rows", flush=True)
    for shard in sorted(manifest["shards"], key=lambda v: v["member"]):
        path = directory / (Path(shard["member"]).stem + ".jsonl")
        if digest(path) != shard["output_sha256"]:
            raise ValueError("Metadata shard digest mismatch")
        origin = "phresh_train" if path.name.startswith("train-") else "phresh_test"
        count = 0
        for line in path.open(encoding="utf-8"):
            row = json.loads(line)
            if row["label"] not in {0, 1}:
                raise ValueError("Invalid training label")
            add(row["url"], row["label"], "PhreshPhish", origin, row["date"], row["lang"], row["page_sha256"])
            count += 1
        assert count == shard["rows"]
        print(f"Encoded {shard['member']}: {len(records):,} total rows", flush=True)
    n = len(records)
    meta = pd.DataFrame(records)
    for key in ("source", "origin", "lang", "date"):
        meta[key] = meta[key].astype("category")
    return meta, pd.DataFrame(raw[:n], columns=FEATURES), pd.DataFrame(aware[:n], columns=FEATURES), dict(excluded)


def partition(meta, inspected_metadata):
    meta = meta.copy()
    dropped = {}
    def remove(mask, reason):
        nonlocal meta
        dropped[reason] = int(mask.sum())
        meta = meta.loc[~mask].copy()
    dates = pd.to_datetime(meta["date"].astype("object"), errors="coerce")
    latest_development = dates.loc[meta["origin"].eq("phresh_train")].max()
    if pd.isna(latest_development):
        raise ValueError("No dated new development rows")
    remove(meta["origin"].eq("phresh_test") & (dates.isna() | dates.le(latest_development)),
           "new_test_not_strictly_later_than_new_development")
    original = {name: set(meta.loc[meta["origin"].eq(f"old_{name}"), "domain"]) for name in ("train", "val", "test")}
    ambiguous = (original["train"] & original["val"]) | (original["train"] & original["test"]) | (original["val"] & original["test"])
    remove(meta["domain"].isin(ambiguous), "canonical_domain_overlap_in_original_splits")
    inspected = set()
    for line in inspected_metadata.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                inspected.add(domain_of(canonicalize_url(json.loads(line)["url"])))
            except (ValueError, UnicodeError):
                pass
    mask = meta["origin"].eq("phresh_test") & meta["domain"].isin(original["train"] | original["val"] | inspected)
    remove(mask, "test_domains_in_original_development_or_inspected_sample")
    new_test_domains = set(meta.loc[meta["origin"].eq("phresh_test"), "domain"])
    remove(meta["origin"].eq("phresh_train") & meta["domain"].isin(original["val"] | original["test"] | new_test_domains),
           "new_development_domains_reserved_for_validation_or_test")
    test_hashes = set(meta.loc[meta["origin"].eq("phresh_test"), "page_hash"].dropna())
    remove(meta["origin"].eq("phresh_train") & meta["page_hash"].isin(test_hashes), "development_page_hashes_in_test")
    meta["split"] = ""
    for name in ("train", "val", "test"):
        meta.loc[meta["origin"].eq(f"old_{name}"), "split"] = name
    meta.loc[meta["origin"].eq("phresh_test"), "split"] = "test"
    new = meta.loc[meta["origin"].eq("phresh_train")]
    forced = new["domain"].isin(original["train"])
    meta.loc[new.index[forced], "split"] = "train"
    free = new.loc[~forced]
    train_idx, val_idx = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42).split(free, groups=free["domain"]))
    meta.loc[free.index[train_idx], "split"] = "train"
    meta.loc[free.index[val_idx], "split"] = "val"
    validation_hashes = set(meta.loc[meta["split"].eq("val"), "page_hash"].dropna())
    remove(meta["split"].eq("train") & meta["page_hash"].isin(validation_hashes), "training_page_hashes_in_validation")
    # Test/validation LABELS must not decide which training rows are retained.
    # Conflict removal is limited to the now-frozen training partition.
    training = meta.loc[meta["split"].eq("train")]
    counts = training.groupby("key", sort=False)["label"].nunique()
    bad_keys = set(counts[counts.gt(1)].index)
    counts = training.loc[training["page_hash"].notna()].groupby("page_hash", sort=False)["label"].nunique()
    bad_hashes = set(counts[counts.gt(1)].index)
    remove(meta["split"].eq("train") & (meta["key"].isin(bad_keys) | meta["page_hash"].isin(bad_hashes)),
           "conflicting_training_labels_only")
    # Retain opposite-label test records rather than arbitrarily selecting one
    # label or cleaning development data based on their outcome.
    remove(meta.duplicated(["split", "key", "label"], keep="last"), "duplicate_canonical_url_label_pairs_within_split")
    assert meta["split"].isin(["train", "val", "test"]).all()
    domains = {name: set(meta.loc[meta["split"].eq(name), "domain"]) for name in ("train", "val", "test")}
    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        assert not domains[a] & domains[b], f"Domain leakage: {a}/{b}"
        pa = set(meta.loc[meta["split"].eq(a), "page_hash"].dropna())
        pb = set(meta.loc[meta["split"].eq(b), "page_hash"].dropna())
        assert not pa & pb, f"Page-hash leakage: {a}/{b}"
    return meta, dropped


def split_description(meta):
    result = {}
    for name, part in meta.groupby("split", observed=True):
        result[name] = {"rows": len(part), "domains": part["domain"].nunique(),
                        "source_labels": [{"source": source, "label": int(label), "n": int(count)}
                                          for (source, label), count in part.groupby(["source", "label"], observed=True).size().items()],
                        "phresh_dates": {str(key): int(value) for key, value in part.loc[part["source"].eq("PhreshPhish"), "date"].value_counts().items() if value},
                        "korean_rows": int(part["lang"].eq("ko").sum())}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--metadata", type=Path, default=ROOT / "data/url_html/recent_metadata")
    parser.add_argument("--inspected-metadata", type=Path, default=ROOT / "data/url_html/phreshphish/eval.jsonl")
    parser.add_argument("--artifacts", type=Path, default=ROOT / "data/url_html/recent_models")
    parser.add_argument("--output", type=Path, default=ROOT / "models/url/evaluation/recent_retraining.json")
    args = parser.parse_args()
    started = time.perf_counter()
    manifest_path = args.metadata / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["html_column_read"] or manifest["target_urls_visited"]:
        raise ValueError("Expected metadata-only preparation")
    frozen_paths = [Path(__file__), Path(__file__).with_name("train_normalization.py"), Path(__file__).with_name("url_features_v3.py"),
                    Path(__file__).with_name("url_features_v2.py"), Path(__file__).parent / "models/v2/V2_A_All.json"]
    frozen = {str(path.relative_to(ROOT)): digest(path) for path in frozen_paths}
    meta, raw, aware, excluded = load_features(args.archive, args.metadata, manifest)
    meta, dropped = partition(meta, args.inspected_metadata)
    description = split_description(meta)
    print(json.dumps({"splits": {key: {"rows": v["rows"], "domains": v["domains"]} for key, v in description.items()}, "drops": dropped}), flush=True)
    train, val, test = (meta.loc[meta["split"].eq(name)] for name in ("train", "val", "test"))
    args.artifacts.mkdir(parents=True, exist_ok=True)
    report = {"source": {"repo": manifest["repo"], "revision": manifest["revision"], "license": manifest["license"],
                         "metadata_manifest_sha256": digest(manifest_path), "transferred_bytes": manifest["transferred_bytes"]},
              "archive_sha256": digest(args.archive), "frozen_code_and_model_sha256": frozen,
              "preprocessing_version": PREPROCESSING_VERSION, "parameters": PARAMETERS,
              "splits": description, "invalid_url_exclusions": excluded, "partition_exclusions": dropped,
              "selection_policy": "Before test prediction: maximize validation phishing recall under <=5% benign FPR in EACH source; tie-break pooled FPR, F1, name",
              "weight_policy": "Each source/label cell has equal total training weight; weights average 1",
              "package_versions": {name: importlib.metadata.version(name) for name in ("xgboost", "scikit-learn", "pandas", "numpy", "tldextract")},
              "methods": {}, "deployment_status": "not_deployed"}
    base_val = baseline.predict_proba(raw.loc[val.index])[:, 1]
    predictors = {"baseline_original": (baseline, THRESHOLD, False),
                  "baseline_recalibrated": (baseline, choose_threshold(val["label"], base_val, val["source"]), False)}
    cell_size = train.groupby(["source", "label"], observed=True)["label"].transform("size").to_numpy()
    cells = train.groupby(["source", "label"], observed=True).ngroups
    weights = len(train) / (cells * cell_size)
    inputs = {"recent_canonical": aware, "recent_structural": structural_matrix(aware)}
    for name in VARIANTS:
        print(f"Fitting {name} on {len(train):,} rows", flush=True)
        fitted = XGBClassifier(**PARAMETERS).fit(inputs[name].loc[train.index], train["label"], sample_weight=weights)
        scores = fitted.predict_proba(inputs[name].loc[val.index])[:, 1]
        cutoff = choose_threshold(val["label"], scores, val["source"])
        predictors[name] = fitted, cutoff, True
        path = args.artifacts / f"{name}.json"
        fitted.save_model(path)
        config = {"threshold": cutoff, "preprocessing_version": PREPROCESSING_VERSION, "positive_label": 1,
                  "features": list(inputs[name].columns), "structural_only": name == "recent_structural",
                  "score_comparison": "Unrounded float32 output promoted to Python float before threshold comparison",
                  "status": "experimental_not_deployed"}
        path.with_name(name + "_config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    for name, (fitted, cutoff, recent) in predictors.items():
        matrix = inputs[name] if recent else raw
        scores = fitted.predict_proba(matrix.loc[val.index])[:, 1]
        report["methods"][name] = {"threshold": cutoff, "validation": grouped_metrics(val, scores, cutoff)}
    contenders = ["baseline_recalibrated", *VARIANTS]
    assert all(all(row["fpr"] <= 0.05 + 1e-12 for row in report["methods"][name]["validation"]["by_source"].values()) for name in contenders)
    selected = sorted(contenders, key=lambda name: (-report["methods"][name]["validation"]["recall"],
                      report["methods"][name]["validation"]["fpr"], -report["methods"][name]["validation"]["f1"], name))[0]
    report["validation_selected_method"] = selected
    print(f"Validation selection FROZEN: {selected}. Now predicting held-out test.", flush=True)
    for name, (fitted, cutoff, recent) in predictors.items():
        matrix = inputs[name] if recent else raw
        scores = fitted.predict_proba(matrix.loc[test.index])[:, 1]
        report["methods"][name]["test"] = grouped_metrics(test, scores, cutoff)
        korean = test["lang"].eq("ko").to_numpy()
        if korean.any():
            report["methods"][name]["korean_test"] = metrics(test.loc[korean, "label"], scores[korean], cutoff)
        if recent:
            path = args.artifacts / f"{name}.json"
            reloaded = XGBClassifier()
            reloaded.load_model(path)
            np.testing.assert_array_equal(scores[:100], reloaded.predict_proba(matrix.loc[test.index[:100]])[:, 1])
            report["methods"][name]["artifact_sha256"] = digest(path)
    chosen_model, cutoff, recent = predictors[selected]
    examples = [prefix + host + suffix for host in ("www.google.com", "www.naver.com", "example.com")
                for prefix in ("https://", "") for suffix in ("", "/")]
    if recent:
        columns = list(inputs[selected].columns)
        matrix = pd.DataFrame([extract_features_v3(url, structural_only=selected == "recent_structural") for url in examples], columns=columns)
        scores = chosen_model.predict_proba(matrix)[:, 1]
        report["selected_root_examples"] = [{"url": url, "score": float(score)} for url, score in zip(examples, scores)]
        for offset in range(0, len(examples), 4):
            assert len(set(map(float, scores[offset:offset + 4]))) == 1
        times = []
        for index in range(110):
            began = time.perf_counter()
            features = extract_features_v3(examples[index % len(examples)], structural_only=selected == "recent_structural")
            chosen_model.predict_proba(pd.DataFrame([features], columns=columns))
            if index >= 10:
                times.append((time.perf_counter() - began) * 1000)
        report["warm_local_cpu_latency_ms"] = {"samples": len(times), "median": float(np.median(times)), "p95": float(np.quantile(times, 0.95)),
                                               "scope": "Feature extraction + single XGBoost prediction; excludes cold loading, networking, HTML and app/backend"}
    report["leakage_checks"] = {"registered_domains_disjoint": True, "available_page_hashes_disjoint": True,
                                 "inspected_external_sample_domains_excluded_from_new_test": True,
                                 "test_labels_used_to_filter_training": False,
                                 "original_archive_page_hashes": "unavailable", "chronological_holdout_all_sources": False,
                                 "phresh_test_strictly_later_than_phresh_development": True}
    report["limitations"] = ["Official public benchmark was studied in earlier archived experiments; this is not an untouched final benchmark.",
                              "Phresh test dates are strictly later than Phresh development. Original archive dates are unavailable, so all-source temporal separation is not established.",
                              "Source labels are retained and may contain errors; no target page was independently relabeled.",
                              "New test excludes original development domains and all domains in the previously inspected 2,000-row sample.",
                              "All candidates use the same paired test rows; original baseline artifact was trained on the older full split.",
                              "Scores are not calibrated probabilities. HTML/reputation features were not trained or evaluated in this run.",
                              "Point estimates on this source do not establish Korean production accuracy or full app latency."]
    assert frozen == {str(path.relative_to(ROOT)): digest(path) for path in frozen_paths}
    report["elapsed_seconds"] = time.perf_counter() - started
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(args.output), "selected": selected,
                      "tests": {name: row["test"]["by_source"] for name, row in report["methods"].items()},
                      "latency": report.get("warm_local_cpu_latency_ms")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
