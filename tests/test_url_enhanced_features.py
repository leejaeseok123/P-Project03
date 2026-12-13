import math
from pathlib import Path
import tempfile
import unittest

from llm.url.reputation import log_rank, load_ranks, sha256_file
from llm.url.url_features_v4 import extract_features_v4, FEATURES_ENHANCED


class EnhancedFeatureTests(unittest.TestCase):
    def test_wrong_or_incomplete_rank_files_fail_instead_of_changing_features(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ranks.csv"
            path.write_text("1,example.org\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "checksum"):
                load_ranks(str(path), "0" * 64)
            with self.assertRaisesRegex(ValueError, "million"):
                load_ranks(str(path), sha256_file(path))

    def test_equivalent_roots_stay_identical(self):
        urls = ["https://WWW.Google.COM", "https://www.google.com/", "www.google.com", "https://www.google.com:443/"]
        first = extract_features_v4(urls[0])
        self.assertEqual(list(first), FEATURES_ENHANCED)
        for url in urls[1:]:
            self.assertEqual(extract_features_v4(url), first)

    def test_sensitive_signals_are_extracted_without_contacting_a_page(self):
        features = extract_features_v4("https://paypal.com@verify-123456.evil.example:8443/login/%2faccount.apk?next=https%3A%2F%2Fother.example#password")
        self.assertEqual(features["HasUserInfo"], 1)
        self.assertEqual(features["HasNonDefaultPort"], 1)
        self.assertEqual(features["HostMaxDigitRun"], 6)
        self.assertEqual(features["QueryURLCount"], 1)
        self.assertEqual(features["DownloadExtension"], 1)
        self.assertGreater(features["AuthTokenCount"], 0)

    def test_brand_feature_distinguishes_registered_domain_and_subdomain(self):
        self.assertEqual(extract_features_v4("https://login.google.com")["BrandInOtherDomainSubdomain"], 0)
        self.assertEqual(extract_features_v4("https://google.com.evil.example")["BrandInOtherDomainSubdomain"], 1)

    def test_missing_reputation_is_unknown_not_a_phishing_label(self):
        self.assertTrue(math.isnan(log_rank("unknown.example", {"known.example": 10})))
        self.assertEqual(log_rank("known.example", {"known.example": 10}), 1.0)
        self.assertEqual(log_rank("known.example", {"known.example": 1}), 0.0)


if __name__ == "__main__":
    unittest.main()
