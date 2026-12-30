"""Compare cache decisions across the same dashboard and activity sequence."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re
import socket
import subprocess
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
PEER = "127.0.0.1"
HOST = "journey.fixture.test"
CSS = {
    "base": "body{background-color:navy}",
    "layout": "div{height:30px}",
    "theme": "div{width:60px}",
    "live": "div{background-color:gold}",
    "activity": "#chart{height:70px}",
}
SHARED = ["base", "layout", "theme", "live"]
DASHBOARD = "/dashboard"
ACTIVITY = "/activity?range=today"


def document(names):
    links = "".join(f'<link rel="stylesheet" href="/{name}.css">' for name in names)
    return f'<!doctype html>{links}<body><div id="chart"></div>'


def configure(root, version):
    public = root / "public"
    public.mkdir()
    for name, sheet in CSS.items():
        (public / (name + ".css")).write_text(sheet)
    (public / "dashboard").write_text(document(SHARED))
    (public / "activity").write_text(document(["activity", *SHARED]))
    key, cert = root / "key.pem", root / "cert.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                    "-nodes", "-days", "1", "-subj", f"/CN={HOST}", "-addext",
                    f"subjectAltName=DNS:{HOST},IP:{PEER}", "-keyout", key, "-out", cert],
                   capture_output=True, check=True, timeout=10)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM if version == 3 else socket.SOCK_STREAM) as probe:
        probe.bind((PEER, 0))
        port = probe.getsockname()[1]
    listen = ("", "ssl;", "ssl; http2 on;", "quic reuseport;")[version]
    config = (ROOT / "tests/cache_journey.conf").read_text()
    nginx = os.environ.get("NGINX_BIN", "nginx")
    if version == 3 and b"--with-debug" in subprocess.check_output([nginx, "-V"], stderr=subprocess.STDOUT, timeout=5):
        config = config.replace("error_log stderr;", "error_log streams.log debug;")
    (root / "peer.conf").write_text(config.replace("LISTENER", f"listen {PEER}:{port} {listen}"))
    return port


@contextmanager
def server(version, setup=configure):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        ports = setup(root, version)
        peer = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", directory + "/",
                                 "-c", "peer.conf", "-e", "stderr"])
        try:
            for _ in range(100):
                if peer.poll() is not None:
                    raise RuntimeError("nginx failed to start")
                if (root / "peer.pid").exists():
                    break
                time.sleep(.02)
            else:
                raise RuntimeError("nginx startup timeout")
            yield root, ports
        finally:
            peer.terminate()
            peer.wait(timeout=5)


def expected():
    def page(url):
        return (url, 200, "")

    def sheet(name, validate=False):
        path = f"/{name}.css"
        return (path, 304, f'"{path}"') if validate else (path, 200, "")

    # A page can add one sheet before the four shared styles. There is
    # never an empty slot after the first dashboard. The live chart's
    # no-cache rule requires validation even on a history traversal.
    return [
        page(DASHBOARD), *(sheet(name) for name in SHARED),
        page(ACTIVITY), sheet("activity"), sheet("live", True),
        page(DASHBOARD), sheet("live", True),
        page(ACTIVITY), sheet("activity"), sheet("live", True),
        page(ACTIVITY), sheet("activity"), *(sheet(name, True) for name in SHARED),
    ]


def quic_streams(path):
    # nginx gives each HTTP/3 request its own access-log number. Its
    # debug trace links that request to the connection owning the stream.
    owners = {}
    requests = {}
    stream_event = re.compile(r"\*(\d+) quic stream id:(0x[0-9a-f]+) (create|recv len:)")
    for line in path.read_text().splitlines():
        event = stream_event.search(line)
        if event:
            handle, stream, action = event.groups()
            if action == "create":
                owners[stream] = handle
            else:
                requests[handle] = owners[stream], int(stream, 16)
    return requests


def check_connections(test, root, version, pooled):
    records = [line.split() for line in (root / "connections.log").read_text().splitlines()]
    test.assertEqual([path for _, _, path in records], [path for path, _, _ in expected()])
    debug = root / "streams.log"
    streams = quic_streams(debug) if version == 3 and debug.exists() else None
    visited = set()
    offset = 0
    # Local hits take no stream. A scoped visit keeps a single
    # connection across every page, child group and callback.
    group_sizes = [len(records)] if pooled else [1, 4, 1, 2, 1, 1, 1, 2, 1, 5]
    for group_size in group_sizes:
        group = records[offset:offset + group_size]
        offset += group_size
        test.assertEqual(len({port for port, _, _ in group}), 1)
        if version == 3 and streams is None:
            continue
        if streams is None:
            parents = {connection for _, connection, _ in group}
        else:
            transfers = [streams[request] for _, request, _ in group]
            test.assertEqual([stream for _, stream in transfers], list(range(0, 4 * group_size, 4)))
            parents = {parent for parent, _ in transfers}
        test.assertEqual(len(parents), 1)
        test.assertFalse(visited & parents)
        visited.update(parents)
    test.assertEqual(offset, len(records))


def journey(test, version, pooled=False):
    with server(version) as (root, port):
        process = subprocess.run(["node", "tests/cache_journey.mjs", f"https://{HOST}:{port}",
                                  PEER, root / "cert.pem", str(version), "pool" if pooled else "groups"],
                                 cwd=ROOT, capture_output=True, timeout=45)
        test.assertEqual(process.returncode, 0, process.stderr[-1500:])
        protocol = ("", "HTTP/1.1", "HTTP/2.0", "HTTP/3.0")[version]
        seen = []
        for line in (root / "seen.log").read_text().splitlines():
            negotiated, method, path, status, validator, cookie, auth = line.split("|")
            test.assertEqual((negotiated, method, cookie, auth), (protocol, "GET", "", ""))
            seen.append((path, int(status), validator))
        durations = json.loads(process.stdout)
        test.assertEqual(len(durations), 5)
        print("HTTP", version, "pool" if pooled else "groups", "five visits (ms)", round(sum(durations), 3))
        check_connections(test, root, version, pooled)
        return seen


def limits(test, version):
    with server(version) as (root, port):
        process = subprocess.run(["node", "tests/cache_scope.mjs", f"https://{HOST}:{port}",
                                  PEER, root / "cert.pem", str(version)],
                                 cwd=ROOT, capture_output=True, timeout=30)
        test.assertEqual(process.returncode, 0, process.stderr[-1500:])
        entries = [line.split("|") for line in (root / "seen.log").read_text().splitlines()]
        for protocol, method, _, _, validator, _, authorization in entries:
            test.assertEqual(protocol, ("", "HTTP/1.1", "HTTP/2.0", "HTTP/3.0")[version])
            test.assertEqual((method, validator, authorization), ("GET", "", ""))
        # No validators are sent while cookies are present. After logout,
        # the new anonymous sheet can be reused locally on /visitor.
        expected_reads = [
            ("/login", ""), ("/base.css", "session=alice"), ("/switch", "session=alice"),
            ("/base.css", "session=bob"), ("/logout", "session=bob"), ("/base.css", ""),
            ("/visitor", ""), ("/after", ""), ("/wrong-type", ""), ("/plain", ""),
            ("/unapproved", ""), ("/redirect", ""), ("/login", ""),
            ("/base.css", "session=alice"), ("/delay", ""),
        ]
        # nginx can still be transmitting the stalled stream during
        # teardown. Check all completed requests and exclude a later sheet.
        seen = [(row[2], row[5]) for row in entries]
        test.assertIn(seen, [expected_reads, [*expected_reads, ("/slow", "")]])


class Journey(unittest.TestCase):
    def test_callback_deadline(self):
        def idle(version):
            with server(version) as (root, port):
                process = subprocess.run(["node", "tests/cache_journey.mjs", f"https://{HOST}:{port}",
                                          PEER, root / "cert.pem", str(version), "idle"],
                                         cwd=ROOT, capture_output=True, timeout=45)
                self.assertEqual(process.returncode, 0, process.stderr[-1500:])
                paths = [row.split("|")[2] for row in (root / "seen.log").read_text().splitlines()]
                self.assertEqual(paths, [path for path, _, _ in expected()[:5]])

        # The long watchdog run is separate from the regular profile suites.
        with ThreadPoolExecutor(max_workers=3) as workers:
            list(workers.map(idle, [1, 2, 3]))

    def test_limits(self):
        for version in (1, 2, 3):
            with self.subTest(version=version):
                limits(self, version)

    def test_reuse(self):
        for version in (1, 2, 3):
            with self.subTest(version=version):
                self.assertEqual(journey(self, version), expected())
                self.assertEqual(journey(self, version, pooled=True), expected())


if __name__ == "__main__":
    unittest.main()
