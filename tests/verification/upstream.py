"""Offline checks for upstream file comparisons."""
from hashlib import sha256
from http.client import IncompleteRead
from io import BytesIO
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from . import drift


REVISION = "1" * 40
PIN = "0" * 40
EXPECTED = "a" * 64


def inventory(*paths):
    return {"upstream": {"wpt": {
        "repository": "https://github.com/web-platform-tests/wpt", "commit": PIN,
        "cases": [{"path": path, "sha256": EXPECTED} for path in paths],
    }}}


class DriftTests(unittest.TestCase):
    def test_inventory(self):
        for project in drift.PROJECTS:
            with self.subTest(project=project):
                files = drift.files(project, drift.INVENTORY)
                self.assertGreater(len(files), 0)
                self.assertEqual(list(files), sorted(files))

    def test_duplicate_paths(self):
        data = inventory("a", "a")
        self.assertEqual(drift.files("wpt", data), {"a": EXPECTED})
        data["upstream"]["wpt"]["cases"][1]["sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            drift.files("wpt", data)

    def test_refuse_invalid_pins(self):
        for path in ("", "/a", "a/../b", r"a\b", "a//b"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                drift.files("wpt", inventory(path))
        data = inventory("a")
        data["upstream"]["wpt"]["repository"] = "https://example.org"
        with self.assertRaises(ValueError):
            drift.files("wpt", data)
        for rev in ("HEAD", "main", "1" * 39, "../" + REVISION):
            with self.subTest(rev=rev), self.assertRaises(ValueError):
                drift.compare("wpt", rev, inventory("a"), self.fail)

    def test_mixed_results(self):
        def read(url):
            self.assertTrue(url.startswith(f"https://raw.githubusercontent.com/web-platform-tests/wpt/{REVISION}/"))
            match url.split("/")[-1]:
                case "a": return EXPECTED
                case "b%23c": return "b" * 64
                case "missing": raise HTTPError(url, 404, "", {}, None)
                case "limited": raise HTTPError(url, 429, "", {}, None)
                case "slow": raise TimeoutError
                case "partial": raise IncompleteRead(b"abc")
                case _: self.fail(url)

        data = inventory("slow", "missing", "b#c", "a", "partial", "limited")
        result = drift.compare("wpt", REVISION, data, read)
        self.assertEqual((result["pinned"], result["candidate"]), (PIN, REVISION))
        self.assertEqual((result["total"], result["errors"], result["not_found"]), (6, 3, 1))
        self.assertEqual((result["unchanged"], result["changed"]), (1, 1))
        self.assertEqual(result["files"][1]["observed"], "b" * 64)

    def test_response_limits(self):
        for length, limit, returned in (("3", 3, True), ("4", 4, False), (None, 2, False)):
            response = BytesIO(b"abc")
            response.status = 200
            response.headers = {"Content-Length": length}
            with patch.object(drift, "urlopen", return_value=response), patch.object(drift, "MAX_BYTES", limit):
                if returned:
                    self.assertEqual(drift.read_digest("unused"), sha256(b"abc").hexdigest())
                else:
                    with self.assertRaises(ValueError):
                        drift.read_digest("unused")


if __name__ == "__main__":
    unittest.main()
