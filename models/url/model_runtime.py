"""Final URL model runtime, with an explicit V2 rollback option."""

from functools import lru_cache
import json
import math
import os
from pathlib import Path

import pandas as pd
from xgboost import XGBClassifier
from urllib.parse import urlsplit

from .predict_url_v2 import predict_url as predict_v2
from .url_features_v2 import FEATURES_V2, extractor
from .url_features_v3 import FEATURES_STRUCTURAL, PREPROCESSING_VERSION, canonicalize_url, extract_features_v3
from .url_features_v4 import FEATURES_ENHANCED, PREPROCESSING_VERSION as ENHANCED_VERSION, extract_features_v4
from .reputation import load_ranks, log_rank

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent / "models/final/enhanced_rank_deep.json"


@lru_cache(maxsize=2)
def _load_candidate(filename):
    path = Path(filename).resolve()
    config = json.loads(path.with_name(path.stem + "_config.json").read_text(encoding="utf-8"))
    structural = config.get("structural_only")
    if not isinstance(structural, bool):
        raise ValueError("Candidate must declare its feature representation")
    version = config.get("preprocessing_version")
    if version == PREPROCESSING_VERSION:
        expected = FEATURES_STRUCTURAL if structural else FEATURES_V2
    elif version == ENHANCED_VERSION and not structural and config.get("feature_set") in {"canonical", "enhanced"}:
        expected = list(FEATURES_ENHANCED if config["feature_set"] == "enhanced" else FEATURES_V2)
        if "reputation_file" in config:
            expected.append("TrancoLogRank")
    else:
        raise ValueError("Candidate preprocessing/feature contract does not match this server")
    if config.get("features") != expected:
        raise ValueError("Candidate preprocessing/feature contract does not match this server")
    if config.get("positive_label") != 1:
        raise ValueError("Candidate must use phishing=1")
    cutoff = float(config["threshold"])
    if not math.isfinite(cutoff) or not 0 <= cutoff <= 1.000000001:
        raise ValueError("Invalid candidate threshold")
    model = XGBClassifier()
    model.load_model(path)
    if model.get_booster().feature_names != expected:
        raise ValueError("Saved model feature names do not match its configuration")
    if "reputation_file" in config:
        ranking = (path.parent / config["reputation_file"]).resolve()
        if not ranking.is_file():
            raise RuntimeError("URL ranking snapshot is missing. Run: python -m models.url.setup_final_model")
        load_ranks(str(ranking), config["reputation_sha256"])
        config["_reputation_path"] = str(ranking)
    return model, config


def candidate_features(url, config):
    if config.get("preprocessing_version", PREPROCESSING_VERSION) == ENHANCED_VERSION and config.get("feature_set") == "enhanced":
        features = extract_features_v4(url)
    else:
        features = extract_features_v3(url, structural_only=config["structural_only"])
    if "reputation_file" in config:
        host = urlsplit(canonicalize_url(url)).hostname or ""
        parts = extractor(host)
        domain = ".".join(value for value in (parts.domain, parts.suffix) if value) if parts.suffix else host
        ranks = load_ranks(config["_reputation_path"], config["reputation_sha256"])
        features["TrancoLogRank"] = log_rank(domain, ranks)
    return features


def predict_url(url: str) -> dict:
    filename = os.environ.get("URL_MODEL_PATH", "").strip()
    if not filename:
        version = os.environ.get("URL_MODEL_VERSION", "final").strip().lower() or "final"
        if version == "v2":
            result = predict_v2(url)
            return {**result, "model_version": "v2", "preprocessing_version": "url-features-v2"}
        if version != "final":
            raise ValueError("URL_MODEL_VERSION must be final or v2")
        filename = str(DEFAULT_MODEL_PATH)
    model, config = _load_candidate(filename)
    features = candidate_features(url, config)
    score = float(model.predict_proba(pd.DataFrame([features], columns=config["features"]))[0, 1])
    if not math.isfinite(score) or not 0 <= score <= 1:
        raise ValueError("Invalid candidate output")
    threshold = float(config["threshold"])
    # Preserve full precision for the validated cutoff, including float32 ties.
    suspicious = score >= threshold
    return {"url": url, "phishing_score": score, "threshold": threshold,
            "is_suspicious": suspicious, "risk_level": "SUSPICIOUS" if suspicious else "LOW",
            "model_version": Path(filename).stem, "preprocessing_version": config.get("preprocessing_version", PREPROCESSING_VERSION),
            "canonical_url": canonicalize_url(url)}
