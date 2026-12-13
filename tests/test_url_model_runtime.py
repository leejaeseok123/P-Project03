import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

from llm.url import model_runtime
from llm.url.url_features_v3 import PREPROCESSING_VERSION
from llm.url.url_features_v2 import FEATURES_V2
from llm.url.url_features_v4 import FEATURES_ENHANCED, PREPROCESSING_VERSION as ENHANCED_VERSION


class CandidateRuntimeTests(unittest.TestCase):
    def test_reputation_does_not_trust_a_brand_in_userinfo_or_another_domain(self):
        config = {"preprocessing_version": ENHANCED_VERSION, "feature_set": "canonical", "structural_only": False,
                  "reputation_file": "ranks.csv", "_reputation_path": "ranks.csv", "reputation_sha256": "test"}
        with patch.object(model_runtime, "load_ranks", return_value={"google.com": 1}):
            for url in ("https://google.com@unknown.example", "https://google.com.unknown.example"):
                self.assertTrue(math.isnan(model_runtime.candidate_features(url, config)["TrancoLogRank"]))

    def test_enhanced_reputation_features_use_the_registered_domain(self):
        config = {"preprocessing_version": ENHANCED_VERSION, "feature_set": "enhanced", "structural_only": False,
                  "reputation_file": "ranks.csv", "_reputation_path": "ranks.csv", "reputation_sha256": "test"}
        with patch.object(model_runtime, "load_ranks", return_value={"example.org": 100}):
            result = model_runtime.candidate_features("https://accounts.example.org/login", config)
        self.assertEqual(list(result), FEATURES_ENHANCED + ["TrancoLogRank"])
        self.assertEqual(result["TrancoLogRank"], 2.0)
        self.assertGreater(result["AuthTokenCount"], 0)

    def test_explicit_v2_preserves_legacy_prediction(self):
        result = {"phishing_score": 0.4, "threshold": 0.4, "is_suspicious": True}
        with patch.dict(os.environ, {"URL_MODEL_PATH": "", "URL_MODEL_VERSION": "v2"}), patch.object(model_runtime, "predict_v2", return_value=result) as old:
            actual = model_runtime.predict_url("https://example.org")
        old.assert_called_once_with("https://example.org")
        self.assertEqual(actual["phishing_score"], result["phishing_score"])
        self.assertEqual(actual["model_version"], "v2")

    def test_validated_threshold_is_not_changed_by_score_rounding(self):
        model = Mock()
        model.predict_proba.return_value = np.array([[0.2, 0.8]], dtype=np.float32)
        cutoff = float(np.nextafter(float(np.float32(0.8)), np.inf))
        config = {"threshold": cutoff, "structural_only": False, "features": FEATURES_V2}
        with patch.dict(os.environ, {"URL_MODEL_PATH": "candidate.json"}), patch.object(model_runtime, "_load_candidate", return_value=(model, config)):
            result = model_runtime.predict_url("https://EXAMPLE.ORG")
        self.assertFalse(result["is_suspicious"])
        self.assertEqual(result["canonical_url"], "https://example.org/")

    def test_mismatched_feature_contract_is_rejected_before_model_load(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            path.with_name("candidate_config.json").write_text(json.dumps({
                "structural_only": False, "features": FEATURES_V2,
                "preprocessing_version": "different-version", "positive_label": 1, "threshold": 0.4,
            }), encoding="utf-8")
            with patch.object(model_runtime, "XGBClassifier") as loader:
                with self.assertRaisesRegex(ValueError, "contract"):
                    model_runtime._load_candidate(str(path))
            loader.assert_not_called()


if __name__ == "__main__":
    unittest.main()
