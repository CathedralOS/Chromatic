"""Compare inventoried source and fixture bytes at an explicit upstream commit."""
from argparse import ArgumentParser
from hashlib import sha256
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

from ..corpus import INVENTORY, REPOSITORIES


PROJECTS = {**REPOSITORIES, "chromium": "chromium/chromium", "whatwg_entities": "whatwg/html-build"}
MAX_BYTES = 16 * 1024 * 1024


def entries(item):
    if isinstance(item, dict):
        if "path" in item:
            yield item["path"], item["sha256"]
        for value in item.values():
            yield from entries(value)
    elif isinstance(item, list):
        for value in item:
            yield from entries(value)


def files(project, inventory):
    upstream = inventory["upstream"][project]
    if upstream["repository"] != "https://github.com/" + PROJECTS[project]:
        raise ValueError("unexpected repository")
    pairs = entries(upstream)
    if project == "chromium":
        pairs = ((u["chromium"], u["chromium_sha256"]) for u in inventory["units"]
                 if isinstance(u.get("chromium"), str))
    result = {}
    for path, digest in pairs:
        if any(part in ("", ".", "..") for part in path.split("/")) or "\\" in path:
            raise ValueError("unsafe inventory path")
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("invalid digest for " + path)
        if result.setdefault(path, digest) != digest:
            raise ValueError("conflicting pins for " + path)
    if not result:
        raise ValueError("no tracked files")
    return dict(sorted(result.items()))


def read_digest(url):
    # Hash bytes only. Candidate data never enters the verified test cache.
    with urlopen(url, timeout=20) as response:
        if response.status != 200:
            raise ValueError("unexpected response status")
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("file exceeds byte limit")
        length = response.headers.get("Content-Length")
        if length is not None and int(length) != len(data):
            raise ValueError("incomplete response")
        return sha256(data).hexdigest()


def compare(project, commit, inventory=INVENTORY, read=read_digest):
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("expected a full Git commit ID")
    pin = inventory["upstream"][project]["commit"]
    prefix = f"https://raw.githubusercontent.com/{PROJECTS[project]}/{commit}/"
    results = []
    counts = dict(unchanged=0, changed=0, not_found=0, errors=0)
    for path, expected in files(project, inventory).items():
        row = {"path": path, "expected": expected}
        try:
            observed = read(prefix + quote(path))
            row["observed"] = observed
            status = "unchanged" if observed == expected else "changed"
        except HTTPError as exc:
            status = "not_found" if exc.code == 404 else "errors"
            row["http_status"] = exc.code
            exc.close()
        except (HTTPException, OSError, ValueError) as exc:
            status = "errors"
            row["error"] = type(exc).__name__
        counts[status] += 1
        results.append({**row, "status": status})
    return {"project": project, "pinned": pin, "candidate": commit, "total": len(results),
            **counts, "files": results}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=PROJECTS)
    parser.add_argument("--against", required=True, help="full 40-character Git commit")
    args = parser.parse_args()
    try:
        report = compare(args.project, args.against)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    if report["errors"] or report["not_found"]:
        return 2
    return int(report["changed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
