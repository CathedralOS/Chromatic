"""Independent headless Chromium run against the local cache journey."""
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from tempfile import TemporaryDirectory
import json
import subprocess
import unittest

from cache_journey import ACTIVITY, DASHBOARD, ROOT, server


def reference():
    # Use same-origin frames for explicit repeated visits, so a back/forward
    # snapshot cannot replace the request path under comparison.
    with server(2) as (root, port), TemporaryDirectory() as profile:
        visits = [DASHBOARD, ACTIVITY, DASHBOARD, ACTIVITY]
        harness = """<!doctype html><link rel="icon" href="data:,"><body><output id="result"></output>
<script>
const visits = VISITS;
const heights = [];
const frame = document.createElement("iframe");
frame.onload = () => {
  heights.push(frame.contentDocument.getElementById("chart").offsetHeight);
  if (heights.length < visits.length) frame.src = visits[heights.length];
  else document.getElementById("result").textContent = JSON.stringify(heights);
};
frame.src = visits[0];
document.body.append(frame);
</script>"""
        (root / "public/compare").write_text(harness.replace("VISITS", json.dumps(visits)))
        public_key = subprocess.check_output(["openssl", "pkey", "-in", root / "key.pem",
                                              "-pubout", "-outform", "DER"])
        digest = b64encode(sha256(public_key).digest()).decode()
        subprocess.run(["node", "tests/cache_reference.mjs", profile, str(port), digest],
                       cwd=ROOT, timeout=30, check=True)
        requests = (root / "seen.log").read_text().splitlines()
        connections = [line.split() for line in (root / "connections.log").read_text().splitlines()]
        return requests, connections


class ChromiumReference(unittest.TestCase):
    def test_reuse(self):
        rows, connections = reference()
        self.assertEqual([path for _, _, path in connections], [row.split("|")[2] for row in rows])
        self.assertEqual(len({connection for _, connection, path in connections if path != "/compare"}), 1)
        css = Counter()
        pages = []
        for row in rows:
            protocol, method, path, status, validator, cookie, auth = row.split("|")
            self.assertEqual((protocol, method, cookie, auth), ("HTTP/2.0", "GET", "", ""))
            if path.endswith(".css"):
                css[path, status, validator] += 1
            else:
                pages.append(path)
                self.assertEqual((status, validator), ("200", ""))
        self.assertEqual(pages, ["/compare", DASHBOARD, ACTIVITY, DASHBOARD, ACTIVITY])
        # Unlike the bounded consumer, Chromium also has space for activity.css.
        expected = Counter((f"/{name}.css", "200", "") for name in ("base", "theme", "layout", "live", "activity"))
        expected["/live.css", "304", '"/live.css"'] = 3
        self.assertEqual(css, expected)


if __name__ == "__main__":
    unittest.main()
