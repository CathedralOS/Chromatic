"""Optional independent browser check of stylesheet order and SRI rejection."""
from base64 import b64encode
from hashlib import sha256
from tempfile import TemporaryDirectory
import gzip
import os
import socket
import subprocess
import time
import unittest

from stylesheet_asset import ASSET, ASSET_PEER, CSS, PAGE, PAGE_PEER, ROOT, credentials, documents

HARNESS = """<!doctype html><link rel="icon" href="data:,"><body><output></output>
<script>
const visits = ['/first', '/middle', '/last', '/wrong-last'];
const heights = [];
const frame = document.createElement('iframe');
frame.onload = () => {
  heights.push(frame.contentDocument.querySelector('div').offsetHeight);
  if (heights.length < visits.length) frame.src = visits[heights.length];
  else document.querySelector('output').textContent = JSON.stringify(heights);
};
frame.src = visits[0];
document.body.append(frame);
</script>"""


def port(peer):
    with socket.socket() as listener:
        listener.bind((peer, 0))
        return str(listener.getsockname()[1])


class StylesheetReference(unittest.TestCase):
    def test_cascade(self):
        with credentials() as (root, _, key), TemporaryDirectory() as profile:
            page_port = port(PAGE_PEER)
            asset_port = port(ASSET_PEER)
            public = root / "public"
            public.mkdir()
            for path, body in documents(ASSET + asset_port).items():
                (public / path[1:]).write_bytes(body)
            (public / "status.css").write_bytes(gzip.compress(CSS))
            (public / "compare").write_text(HARNESS)

            config = (ROOT / "tests/stylesheet_asset.conf").read_text().replace(" quic reuseport;", " ssl; http2 on;")
            (root / "peer.conf").write_text(config.replace("PAGE_PORT", page_port).replace("ASSET_PORT", asset_port))
            public_key = subprocess.check_output(["openssl", "pkey", "-in", key, "-pubout", "-outform", "DER"])
            digest = b64encode(sha256(public_key).digest()).decode()
            peer = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", str(root) + "/",
                                     "-c", "peer.conf", "-e", "stderr"])
            try:
                time.sleep(.3)
                self.assertIsNone(peer.poll())
                subprocess.run(["node", "tests/cache_reference.mjs", profile, page_port, digest, "sheets"],
                               cwd=ROOT, timeout=30, check=True)
            finally:
                peer.terminate()
                peer.wait(timeout=5)

            observed = [line.split("|") for line in (root / "observed.log").read_text().splitlines()]
            shared = [row for row in observed if row[1] == ASSET_PEER]
            self.assertEqual(shared, [[ASSET[8:] + asset_port, ASSET_PEER, "GET", "/status.css",
                                       PAGE + page_port, "", "", "", "", ""]])
            pages = [row[3] for row in observed if row[1] == PAGE_PEER and not row[3].endswith(".css")]
            self.assertEqual(pages, ["/compare", "/first", "/middle", "/last", "/wrong-last"])


if __name__ == "__main__":
    unittest.main()
