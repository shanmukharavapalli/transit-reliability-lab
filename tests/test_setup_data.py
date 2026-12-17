import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError

import setup_data


class SetupDataTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "2025.parquet"
        self.payload = b"fixture archive bytes"
        self.manifest = {
            "url": "https://example.invalid/archive",
            "size_bytes": len(self.payload),
            "sha256": hashlib.sha256(self.payload).hexdigest(),
        }

    def test_existing_valid_file_never_downloads(self):
        self.path.write_bytes(self.payload)
        with patch.object(setup_data, "urlopen") as request:
            setup_data.prepare(self.path, self.manifest, download=True)
        request.assert_not_called()
        self.assertEqual(self.path.read_bytes(), self.payload)

    def test_missing_file_without_opt_in_does_not_write_or_request(self):
        with patch.object(setup_data, "urlopen") as request:
            with self.assertRaises(FileNotFoundError):
                setup_data.prepare(self.path, self.manifest)
        request.assert_not_called()
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_existing_wrong_hash_is_preserved(self):
        wrong = b"x" * len(self.payload)
        self.path.write_bytes(wrong)
        with patch.object(setup_data, "urlopen") as request:
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                setup_data.prepare(self.path, self.manifest, download=True)
        request.assert_not_called()
        self.assertEqual(self.path.read_bytes(), wrong)

    def test_verified_download_is_published_without_partial_file(self):
        with patch.object(setup_data, "urlopen", return_value=io.BytesIO(self.payload)):
            setup_data.prepare(self.path, self.manifest, download=True)
        self.assertEqual(self.path.read_bytes(), self.payload)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_bad_downloads_leave_no_target_or_temporary_file(self):
        for payload in [b"short", b"x" * len(self.payload), self.payload * 2]:
            with self.subTest(payload=payload):
                with patch.object(setup_data, "urlopen", return_value=io.BytesIO(payload)):
                    with self.assertRaises(ValueError):
                        setup_data.prepare(self.path, self.manifest, download=True)
                self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_network_failure_cleans_up(self):
        with patch.object(setup_data, "urlopen", side_effect=URLError("offline")):
            with self.assertRaises(URLError):
                setup_data.prepare(self.path, self.manifest, download=True)
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_concurrent_destination_is_not_overwritten(self):
        real_link = setup_data.os.link

        def competing_link(source, destination):
            destination.write_bytes(b"other process")
            real_link(source, destination)

        with (
            patch.object(setup_data, "urlopen", return_value=io.BytesIO(self.payload)),
            patch.object(setup_data.os, "link", side_effect=competing_link),
        ):
            with self.assertRaises(FileExistsError):
                setup_data.prepare(self.path, self.manifest, download=True)
        self.assertEqual(self.path.read_bytes(), b"other process")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_manifest_matches_existing_analysis_checksum(self):
        from baseline_delay import EXPECTED_SHA
        manifest = json.loads(setup_data.MANIFEST.read_text())
        self.assertEqual(manifest["sha256"], EXPECTED_SHA)
        self.assertIn(f"/resolve/{manifest['revision']}/", manifest["url"])


if __name__ == "__main__":
    unittest.main()
