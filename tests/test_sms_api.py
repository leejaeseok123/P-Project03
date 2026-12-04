import unittest
import warnings

from fastapi.testclient import TestClient
from sklearn.exceptions import InconsistentVersionWarning

# Loading the saved model with another sklearn version must fail validation.
warnings.filterwarnings("error", category=InconsistentVersionWarning)

from llm.app import app


class SMSAPITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def test_sms_with_real_baseline(self):
        response = self.client.post(
            "/internal/sms",
            json={
                "id": "sms-001",
                "text": "엄마 폰이 고장 났어. 상품권 사서 보내줘. https://example.com",
            },
        )
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["id"], "sms-001")
        self.assertIn(result["risk_level"], {"low", "medium", "high"})
        self.assertIsInstance(result["score"], float)
        self.assertGreaterEqual(result["score"], 0)
        self.assertLessEqual(result["score"], 1)
        self.assertTrue(result["summary"])
        self.assertIsInstance(result["reasons"], list)
        self.assertEqual(result["details"]["urls"], ["https://example.com"])
        self.assertIsInstance(result["details"]["suspicious_texts"], list)

    def test_empty_sms_is_unknown(self):
        for text in ["", " \n\t"]:
            with self.subTest(text=text):
                response = self.client.post(
                    "/internal/sms", json={"id": "empty", "text": text}
                )
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result["risk_level"], "unknown")
                self.assertIsNone(result["score"])
                self.assertEqual(result["details"], {"urls": [], "suspicious_texts": []})

    def test_invalid_requests_are_rejected(self):
        for payload in [
            {"id": "missing-text"},
            {"text": "hello"},
            {"id": "", "text": "hello"},
            {"id": "null-text", "text": None},
            {"id": "numeric-text", "text": 123},
            {"id": "too-long", "text": "가" * 10001},
        ]:
            with self.subTest(id=payload.get("id")):
                response = self.client.post("/internal/sms", json=payload)
                self.assertEqual(response.status_code, 422)

    def test_existing_endpoints(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        response = self.client.post(
            "/internal/url", json={"id": "url-001", "url": "https://example.com"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], "url-001")
        self.assertEqual(response.json()["details"]["domain"], "example.com")


if __name__ == "__main__":
    unittest.main()
