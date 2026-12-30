"""Confirm HTTP/3 document authority and replace a live resolver answer."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest

from quic import DOC, ROOT, render, stop

WORKER = ROOT / "build/targets/origin_quic_doq/chromatic_origin_quic_doq"


def certificate(folder, name):
    subprocess.run([
        "openssl", "req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-days", "1",
        "-nodes", "-x509", "-subj", f"/CN={name}", "-addext", f"subjectAltName=DNS:{name}",
        "-keyout", f"{name}.key", "-out", f"{name}.pem",
    ], cwd=folder, stderr=subprocess.PIPE, check=True, timeout=10)


def listener(peer):
    family = socket.AF_INET6 if peer == "::1" else socket.AF_INET
    channel = socket.socket(family, socket.SOCK_DGRAM)
    channel.bind((peer, 0))
    return channel


class ConfirmedOrigin(unittest.TestCase):
    def test_ipv4(self):
        self.exchange("127.0.0.1", "A")

    def test_ipv6(self):
        self.exchange("::1", "AAAA")

    def exchange(self, peer, family):
        with tempfile.TemporaryDirectory() as directory, listener(peer) as silent:
            folder = Path(directory)
            with listener(peer) as dns, listener(peer) as site:
                resolver_port = dns.getsockname()[1]
                port = site.getsockname()[1]
            origin = f"https://page.example.test:{port}"
            certificate(folder, "page.example.test")
            certificate(folder, "resolver.test")
            (folder / "zone").write_text(f"""$ORIGIN example.test.
$TTL 60
@ IN SOA ns hostmaster 1 300 300 3600 45
@ IN NS ns
ns IN A 192.0.2.53
page IN {family} {peer}
_{port}._https.page IN HTTPS 1 page.example.test. alpn="h3" port={port}
""")
            address = "[::1]" if peer == "::1" else peer
            (folder / "knot.conf").write_text(f"""server:
    rundir: {folder}
    async-start: off
    udp-workers: 1
    tcp-workers: 1
    background-workers: 1
    listen-quic: {peer}@{resolver_port}
    key-file: {folder}/resolver.test.key
    cert-file: {folder}/resolver.test.pem
database:
    storage: {folder}
log:
  - target: stdout
    any: info
zone:
  - domain: example.test
    file: {folder}/zone
""")
            (folder / "nginx.conf").write_text(f"""daemon off;
master_process off;
pid peer.pid;
error_log stderr;
events {{}}
http {{
    client_body_temp_path body;
    proxy_temp_path proxy;
    fastcgi_temp_path fastcgi;
    uwsgi_temp_path uwsgi;
    scgi_temp_path scgi;
    log_format visit '$request_uri $http3 $ssl_server_name $http_cookie';
    access_log seen.log visit;
    ssl_protocols TLSv1.3;
    default_type text/html;
    server {{
        listen {address}:{port} quic reuseport;
        ssl_certificate page.example.test.pem;
        ssl_certificate_key page.example.test.key;
        location = /begin {{
            add_header Set-Cookie 'session=known; Path=/; Secure; HttpOnly';
            return 200 '<!doctype html><p>begin</p>';
        }}
        location = /next {{ absolute_redirect off; return 302 /final; }}
        location = /final {{ return 200 '{DOC.decode()}'; }}
        location / {{ return 403; }}
    }}
}}
""")
            ca = str(folder / "page.example.test.pem")
            dns_ca = str(folder / "resolver.test.pem")
            args = [origin, peer, ca, "omit", peer, str(resolver_port), "resolver.test", dns_ca, peer, peer]
            for position, bad in [(4, "host.test"), (5, "0853"), (6, "127.0.0.1"), (7, "ca.pem"), (8, ""), (9, "bad")]:
                malformed = args.copy()
                malformed[position] = bad
                refused = subprocess.run([WORKER, *malformed], input=b"", capture_output=True, timeout=5)
                self.assertIn(refused.returncode, (64, 77))
                self.assertEqual(refused.stdout, b"")
            for mode in ("signed-cors", "signed-refresh", "cors-refresh", "page-cache", "site-cache", "cached-styles", "signed-cache", "signed-styles"):
                refused = subprocess.run([WORKER, *args, mode], input=b"", capture_output=True, timeout=5)
                self.assertEqual((refused.returncode, refused.stdout), (64, b""))
            with (folder / "peer.log").open("wb") as log:
                peers = []
                try:
                    for command in [
                        [os.environ.get("KNOTD", "knotd"), "-c", str(folder / "knot.conf")],
                        [os.environ.get("NGINX_BIN", "nginx"), "-p", directory + "/", "-c", "nginx.conf"],
                    ]:
                        peers.append(subprocess.Popen(command, cwd=folder, stdout=log, stderr=log))
                    for _ in range(100):
                        if (folder / "knot.sock").exists() and (folder / "seen.log").exists():
                            break
                        if any(process.poll() is not None for process in peers):
                            self.fail((folder / "peer.log").read_text())
                        time.sleep(0.03)
                    with subprocess.Popen([
                        "node", "tests/origin_doq.mjs", origin, peer, ca, dns_ca, str(resolver_port),
                        str(folder / "knot.sock"), family, str(silent.getsockname()[1]),
                    ], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as client:
                        silent.settimeout(6)
                        try:
                            datagram, _ = silent.recvfrom(2048)
                            self.assertGreaterEqual(len(datagram), 1200)
                            image, errors = client.communicate(b"abort", timeout=25)
                        except (TimeoutError, subprocess.TimeoutExpired):
                            client.kill()
                            _, errors = client.communicate()
                            self.fail(errors.decode() + (folder / "peer.log").read_text())
                        self.assertEqual(client.returncode, 0, errors.decode() + (folder / "peer.log").read_text())
                    self.assertEqual(image, render(DOC))
                    self.assertEqual((folder / "seen.log").read_text().splitlines(), [
                        "/begin h3 page.example.test -",
                        "/next h3 page.example.test session=known",
                        "/final h3 page.example.test session=known",
                    ])
                finally:
                    for process in peers:
                        stop(process)


if __name__ == "__main__":
    unittest.main()
