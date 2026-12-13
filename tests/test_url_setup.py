import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from llm.url.setup_final_model import ensure_snapshot


class URLSetupTests(unittest.TestCase):
    def test_verified_snapshot_requires_no_network(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            data = b"verified snapshot"
            (path / "snapshot.json").write_text(json.dumps({"sha256": hashlib.sha256(data).hexdigest()}), encoding="utf-8")
            (path / "tranco-GVWK.csv").write_bytes(data)
            with patch("llm.url.setup_final_model.httpx.Client") as client:
                self.assertEqual(ensure_snapshot(path).read_bytes(), data)
            client.assert_not_called()

    def test_bad_download_does_not_replace_existing_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "snapshot.json").write_text(json.dumps({"sha256": "0" * 64, "source": "https://example.org/snapshot"}), encoding="utf-8")
            (path / "tranco-GVWK.csv").write_bytes(b"existing")
            client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"wrong download")))
            with patch("llm.url.setup_final_model.httpx.Client", return_value=client):
                with self.assertRaisesRegex(ValueError, "checksum"):
                    ensure_snapshot(path)
            self.assertEqual((path / "tranco-GVWK.csv").read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()
