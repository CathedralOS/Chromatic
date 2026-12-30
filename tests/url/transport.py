"""Frame URL batches and validate observations from each backend."""
from io import BytesIO
import json
import re
from struct import pack, unpack
from subprocess import PIPE, run

from ..corpus import ROOT, UPSTREAM

REQUIRED = ("href", "protocol", "username", "password", "host", "hostname",
            "port", "pathname", "search", "hash")
FIELDS = (*REQUIRED, "origin", "searchParams")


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
