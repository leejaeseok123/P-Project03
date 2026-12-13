import os
from pathlib import Path
import unittest
from unittest.mock import patch


SNAPSHOT = Path(__file__).resolve().parents[1] / "llm/url/models/reputation/tranco-GVWK.csv"


@unittest.skipUnless(SNAPSHOT.is_file(), "Run python -m llm.url.setup_final_model for real-model API checks")
class FinalURLAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from llm.app import app
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def test_default_final_model_is_consistent_for_root_urls(self):
        with patch.dict(os.environ, {"URL_MODEL_PATH": "", "URL_MODEL_VERSION": "final"}):
            for domain in ("www.google.com", "www.naver.com", "example.com"):
                results = []
                for suffix in ("", "/"):
                    response = self.client.post("/internal/url", json={"id": "url-final", "url": f"https://{domain}{suffix}"})
                    self.assertEqual(response.status_code, 200, response.text)
                    result = response.json()
                    self.assertEqual(result["details"]["model_version"], "enhanced_rank_deep")
                    self.assertEqual(result["risk_level"], "low")
                    self.assertAlmostEqual(result["details"]["decision_threshold"], 0.7581841945648194)
                    results.append(result)
                self.assertEqual(results[0]["score"], results[1]["score"])

    def test_explicit_v2_rollback_preserves_the_api_contract(self):
        with patch.dict(os.environ, {"URL_MODEL_PATH": "", "URL_MODEL_VERSION": "v2"}):
            response = self.client.post("/internal/url", json={"id": "rollback", "url": "https://www.google.com"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["details"]["model_version"], "v2")

    def test_final_model_rejects_non_http_schemes(self):
        with patch.dict(os.environ, {"URL_MODEL_PATH": "", "URL_MODEL_VERSION": "final"}):
            response = self.client.post("/internal/url", json={"id": "invalid", "url": "ftp://example.com"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
