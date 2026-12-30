"""Compare offline URL constructor results to the pinned WPT data.

WPT contributors, BSD-3-Clause. Use the JSON as data only. Never request
a fixture URL. Case numbers are one-based, excluding comment strings.
"""
import argparse
from hashlib import sha256
from io import BytesIO
from struct import pack, unpack
import json
import re
from subprocess import PIPE, run

from corpus import INVENTORY, ROOT, UPSTREAM, wpt_file

REQUIRED = ("href", "protocol", "username", "password", "host", "hostname",
            "port", "pathname", "search", "hash")
FIELDS = (*REQUIRED, "origin", "searchParams")


def fixtures():
    suite = UPSTREAM["wpt"]["url"]
    data = json.loads(wpt_file(suite).decode("utf-8"))
    cases = []
    invalid = 0
    for item in data:
        if isinstance(item, str):
            continue
        if not isinstance(item["input"], str) or not isinstance(item["base"], (str, type(None))):
            raise ValueError("Malformed WPT URL input")
        expected = {k: v for k, v in item.items() if k not in ("input", "base", "comment", "relativeTo")}
        if expected.get("failure") is True and len(expected) == 1:
            invalid += 1
        elif (not set(REQUIRED) <= expected.keys() <= set(FIELDS)
              or not all(isinstance(v, str) for v in expected.values())):
            raise ValueError("Unknown WPT URL expectation")
        cases.append(((item["input"], item["base"]), expected))
    if (not cases or len(cases) != suite["cases"] or invalid != suite["failures"]
            or len(cases) - invalid != suite["successes"] or len(data) - len(cases) != suite["comments"]):
        raise ValueError("URL fixture counts changed")
    return cases


def reference(backend, inputs):
    result = run(["node", "tools/reference/url.mjs", backend], cwd=ROOT,
                 input=json.dumps(inputs).encode(), stdout=PIPE, timeout=35, check=True)
    data = json.loads(result.stdout)
    if data["backend"] != backend:
        raise ValueError("Wrong URL backend")
    if backend == "chromium":
        pin = UPSTREAM["chromium"]
        if (data["revision"] != "@" + pin["commit"] or data["version"].split("/")[-1] != pin["version"]):
            raise ValueError("Chromium reference revision drift")
    rows = data.pop("rows")
    print(json.dumps(data, sort_keys=True))
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Missing constructor result")
        if row.get("failure") is True and len(row) == 1:
            continue
        if row.keys() != set(FIELDS) or not all(isinstance(v, str) for v in row.values()):
            raise ValueError("Malformed constructor result")
    return rows


def frame(inputs):
    payload = bytearray()
    for value, base in inputs:
        source = value.encode()
        context = b"" if base is None else base.encode()
        if len(context) >= 65535:
            raise ValueError("Base too long")
        payload.extend(pack(">HH", len(source), 65535 if base is None else len(context)))
        payload.extend(source)
        payload.extend(context)
    if not payload or len(payload) >= 32768:
        raise ValueError("Invalid URL batch size")
    return payload


def ascii_field(stream, size):
    value = stream.read(size).decode("ascii")
    if len(value) != size:
        raise ValueError("Truncated URL field")
    return value


def lengths(stream, count):
    data = stream.read(2 * count)
    if len(data) != 2 * count:
        raise ValueError("Truncated URL offsets")
    return unpack(f">{count}H", data)


def decode(payload, count):
    stream = BytesIO(payload)
    for _ in range(count):
        kind = stream.read(1)
        if kind == b"U":
            yield None
            continue
        if kind == b"I":
            yield {"failure": True}
            continue
        if kind == b"C":
            raise ValueError("URL harness capacity exceeded")
        if kind not in (b"R", b"O", b"H", b"A", b"F"):
            raise ValueError("Bad URL record")
        user, split, host, name_end, path, path_end, query_end, end = lengths(stream, 8)
        href = ascii_field(stream, end)
        if (not path <= path_end <= query_end <= end
                or (query_end != path_end and href[path_end] != "?")
                or (end != query_end and href[query_end] != "#")):
            raise ValueError("Malformed URL suffix")
        if kind in (b"O", b"H"):
            protocol = href[:user]
            if (not user == split == host == name_end <= path
                    or not re.fullmatch(r"[a-z][a-z0-9+.-]*:", protocol)
                    or protocol in ("http:", "https:", "ws:", "wss:", "ftp:", "file:")):
                raise ValueError("Malformed hostless URL spans")
            pathname = href[path:path_end]
            guard = "/." if pathname.startswith("//") else ""
            if href[user:path] != guard or pathname.startswith("/") != (kind == b"H"):
                raise ValueError("Malformed hostless path")
            expected_origin = "null"
        else:
            if (not user <= split <= host <= name_end <= path
                    or (path != name_end and href[name_end] != ":")
                    or (path < path_end and href[path] != "/")):
                raise ValueError("Malformed authority spans")
            protocol = href[:user-2]
            if kind == b"R":
                if (href[:user] not in ("http://", "https://", "ws://", "wss://", "ftp://")
                        or host == name_end or path == path_end):
                    raise ValueError("Malformed network URL spans")
                expected_origin = href[:user] + href[host:path]
            elif kind == b"F":
                if (href[:user] != "file://" or user != host or path != name_end
                        or path == path_end):
                    raise ValueError("Malformed file authority")
                expected_origin = "null"
            else:
                if (not re.fullmatch(r"[a-z][a-z0-9+.-]*://", href[:user])
                        or protocol in ("http:", "https:", "ws:", "wss:", "ftp:", "file:")
                        or (host == name_end and (user != host or path != host))):
                    raise ValueError("Malformed non-special authority")
                expected_origin = "null"
            if user != host and (href[host-1] != "@" or split >= host or
                                 (split < host-1 and href[split] != ":")):
                raise ValueError("Malformed credential spans")
        form = ascii_field(stream, lengths(stream, 1)[0])
        origin = ascii_field(stream, lengths(stream, 1)[0])
        if protocol == "blob:":
            if origin != "null" and not re.fullmatch(r"https?://[^/?#@\s]+", origin):
                raise ValueError("Malformed blob origin")
        elif origin != expected_origin:
            raise ValueError("Invalid serialized origin")
        query = href[path_end:query_end]
        fragment = href[query_end:end]
        yield dict(href=href, searchParams=form, origin=origin, protocol=protocol,
                   username=href[user:split], password=href[split+1:host-1],
                   host=href[host:path] if kind in (b"R", b"A", b"F") else "", hostname=href[host:name_end],
                   port=href[name_end+1:path] if kind in (b"R", b"A", b"F") else "", pathname=href[path:path_end],
                   search="" if query == "?" else query, hash="" if fragment == "#" else fragment)
    if stream.read(1):
        raise ValueError("Unexpected trailing URL record")


def native(backend, inputs):
    command = {
        "native": [ROOT / "build/targets/url/url_tests"],
        "psi": ["omega", "run", "targets/url/build.omg"],
        "icu": [ROOT / "build/targets/url-icu/url_icu"],
    }[backend]
    result = run(command, cwd=ROOT, input=frame(inputs), stdout=PIPE, check=True,
                 timeout=180 if backend == "psi" else 15)
    return list(decode(result.stdout, len(inputs)))


def compare(cases, rows):
    failures = []
    unsupported = []
    for number, ((pair, expected), actual) in enumerate(zip(cases, rows, strict=True), 1):
        if actual is None:
            unsupported.append(number)
            continue
        if any(actual.get(key) != value for key, value in expected.items()):
            print(f"FAIL #{number} {pair!r} expected {expected!r}, got {actual!r}")
            failures.append((number, actual))
    counts = dict(total=len(cases), passed=len(cases) - len(failures) - len(unsupported),
                  failed=len(failures), unrun=len(unsupported))
    if unsupported:
        print("Unsupported case numbers", unsupported)
        counts["unrun_sha256"] = sha256(json.dumps(unsupported).encode()).hexdigest()
    if failures:
        counts["failures"] = [number for number, _ in failures]
        counts["observed_sha256"] = sha256(json.dumps(failures, sort_keys=True).encode()).hexdigest()
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", required=True, choices=("node", "chromium", "native", "psi", "icu"))
    parser.add_argument("--check-baseline", action="store_true")
    args = parser.parse_args()
    cases = fixtures()
    runner = native if args.backend in ("native", "psi", "icu") else reference
    rows = runner(args.backend, [pair for pair, _ in cases])
    observed = compare(cases, rows)
    print(json.dumps(observed))
    if args.check_baseline:
        name = "url.absolute" if args.backend in ("native", "psi") else "compare.url"
        if args.backend == "icu":
            name = "url.international"
        unit = next(u for u in INVENTORY["units"] if u["id"] == name)
        if observed != unit["baseline"]["url" if args.backend == "icu" else args.backend]:
            print("URL results changed")
            return 1
        print("Results match the recorded baseline.")
        return 0
    return int(bool(observed["failed"] or observed["unrun"]))


if __name__ == "__main__":
    raise SystemExit(main())
