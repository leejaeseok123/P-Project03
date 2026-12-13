import unittest

from llm.url.url_features_v3 import canonicalize_url, extract_features_v3, FEATURES_STRUCTURAL


class URLNormalizationTests(unittest.TestCase):
    def test_equivalent_root_urls_have_identical_features(self):
        urls = ["https://WWW.Google.COM", "https://www.google.com/", "https://www.google.com:443/",
                "www.google.com", "//www.google.com/", "https://www.google.com./"]
        for structural in (False, True):
            expected = extract_features_v3(urls[0], structural_only=structural)
            for url in urls:
                with self.subTest(url=url, structural=structural):
                    self.assertEqual(extract_features_v3(url, structural_only=structural), expected)

    def test_nonroot_paths_and_query_information_are_preserved(self):
        for path in ("/login", "/login/", "/a%2Fb", "/a/b", "/?b=2&a=1", "/?a=1&b=2", "/#verify"):
            with self.subTest(path=path):
                self.assertEqual(canonicalize_url("https://example.org" + path), "https://example.org" + path)
        self.assertNotEqual(extract_features_v3("https://example.org/login"),
                            extract_features_v3("https://example.org/login/"))

    def test_scheme_aware_and_structural_contracts_differ(self):
        self.assertNotEqual(extract_features_v3("http://example.org/a"), extract_features_v3("https://example.org/a"))
        self.assertEqual(extract_features_v3("http://example.org/a", structural_only=True),
                         extract_features_v3("https://example.org/a", structural_only=True))
        self.assertEqual(list(extract_features_v3("https://example.org", structural_only=True)), FEATURES_STRUCTURAL)

    def test_idna_ipv6_and_nondefault_ports(self):
        self.assertEqual(canonicalize_url("https://예시.한국"), "https://xn--vv4b11d.xn--3e0b707e/")
        self.assertEqual(canonicalize_url("https://[2001:0db8::1]:443"), "https://[2001:db8::1]/")
        self.assertEqual(canonicalize_url("https://example.org:8443/a"), "https://example.org:8443/a")
        self.assertEqual(canonicalize_url("http://example.org:80"), "http://example.org/")

    def test_credential_urls_are_not_silently_rewritten_as_benign_hosts(self):
        self.assertEqual(canonicalize_url("https://trusted.example@other.example/login"),
                         "https://trusted.example@other.example/login")

    def test_invalid_urls_raise_before_training_or_prediction(self):
        for url in (None, "", " ", "x" * 8193, "ftp://example.org/a", "https://", "https://example.org:bad",
                    "https://example.org\\@127.0.0.1", "https://example.org/\nsecret"):
            with self.subTest(url=url):
                with self.assertRaises((ValueError, UnicodeError)):
                    canonicalize_url(url)



if __name__ == '__main__':
    unittest.main()
