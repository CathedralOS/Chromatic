"""Read pinned test data. Only complete, checksum-verified files enter the cache."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = json.loads((ROOT / "docs/inventory.json").read_bytes())
UPSTREAM = INVENTORY["upstream"]
REPOSITORIES = {"wpt": "web-platform-tests/wpt", "html5lib": "html5lib/html5lib-tests"}


def pinned_file(project, entry):
    repo = REPOSITORIES[project]
    revision = UPSTREAM[project]["commit"]
    path = entry["path"]
    digest = entry["sha256"]
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError(f"Invalid SHA-256 for {project}/{path}")
    directory = ROOT / "build" / "corpus" / project
    cached = directory / f"{digest}-{Path(path).name}"
    if cached.exists():
        data = cached.read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"{project} checksum mismatch, inspect {cached}")
        return data

    # Older checkouts keyed by basename. Only reuse an exact content match.
    legacy = ROOT / "build" / f"{project}-{revision}-{Path(path).name}"
    data = legacy.read_bytes() if legacy.exists() else None
    if data is None or sha256(data).hexdigest() != digest:
        url = f"https://raw.githubusercontent.com/{repo}/{revision}/{path}"
        with urlopen(url, timeout=30) as response:
            data = response.read()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"{project} checksum mismatch for {path}")
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as staging:
        partial = Path(staging) / "data"
        partial.write_bytes(data)
        partial.replace(cached)
    return data


def wpt_file(suite):
    return pinned_file("wpt", suite)
