"""Inventory the pinned Test262 inputs without executing or extracting them."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import yaml

from ..corpus import INVENTORY, ROOT, UPSTREAM

MAX_ARCHIVE = 64 * 1024 * 1024
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
REPOSITORY = "https://github.com/tc39/test262"


def archive(pin, directory):
    commit = pin["commit"]
    digest = pin["archive_sha256"]
    if (pin["repository"] != REPOSITORY or not re.fullmatch("[0-9a-f]{40}", commit)
            or not re.fullmatch("[0-9a-f]{64}", digest)):
        raise ValueError("invalid Test262 pin")
    cached = directory / f"{commit}.tar.gz"
    if cached.exists():
        with cached.open("rb") as stream:
            data = stream.read(MAX_ARCHIVE + 1)
    else:
        url = f"https://codeload.github.com/tc39/test262/tar.gz/{commit}"
        with urlopen(url, timeout=60) as stream:
            data = stream.read(MAX_ARCHIVE + 1)
    if len(data) > MAX_ARCHIVE or sha256(data).hexdigest() != digest:
        raise ValueError("Test262 archive exceeds limit or failed identity check")
    if not cached.exists():
        directory.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=directory) as stage:
            path = Path(stage) / "download"
            path.write_bytes(data)
            path.replace(cached)
    return data


def variants(flags):
    if "noStrict" in flags and "onlyStrict" in flags:
        raise ValueError("contradictory strictness flags")
    if "module" in flags:
        return ["module"]
    if "raw" in flags:
        return ["raw"]
    if "noStrict" in flags:
        return ["sloppy"]
    if "onlyStrict" in flags:
        return ["strict"]
    return ["sloppy", "strict"]


def case(path, data):
    header, end, _ = data.partition(b"/*---")[2].partition(b"---*/")
    if not end or not header or len(header) > 64 * 1024:
        raise ValueError(f"invalid metadata delimiters in {path}")
    metadata = yaml.load(header, Loader=yaml.CSafeLoader)
    if not isinstance(metadata, dict):
        raise ValueError(f"invalid front matter in {path}")
    row = {"path": path, "sha256": sha256(data).hexdigest()}
    for field in ("flags", "features", "includes"):
        items = metadata.get(field, [])
        if not isinstance(items, list) or any(not isinstance(value, str) for value in items):
            raise ValueError(f"invalid {field} in {path}")
        row[field] = items
    row["modes"] = variants(row["flags"])
    if "negative" in metadata:
        negative = metadata["negative"]
        if (not isinstance(negative, dict) or negative.get("phase") not in ("parse", "resolution", "runtime")
                or not isinstance(negative.get("type"), str)):
            raise ValueError(f"invalid negative in {path}")
        row["negative"] = negative
    return row


def index(data, pin, output):
    unusual_names = []
    notices = {notice["path"]: notice["sha256"] for notice in pin.get("notices", [])}
    seen = set()
    areas, modes, phases = Counter(), Counter(), Counter()
    harness = fixtures = total = 0
    manifest = sha256()
    prefix = f"test262-{pin['commit']}/"
    with tarfile.open(fileobj=BytesIO(data), mode="r|gz") as source:
        for member in source:
            if member.isdir():
                continue
            path = member.name.removeprefix(prefix)
            if (path == member.name or path in seen or not member.isfile() or "\\" in path
                    or any(part in ("", ".", "..") for part in path.split("/"))):
                raise ValueError(f"unexpected archive entry {member.name}")
            seen.add(path)
            total += member.size
            if total > MAX_TOTAL or not 0 <= member.size <= MAX_FILE:
                raise ValueError("Test262 content exceeds size limit")
            if path in notices:
                if sha256(source.extractfile(member).read()).hexdigest() != notices.pop(path):
                    raise ValueError(f"Test262 notice drift: {path}")
                continue
            if path.startswith("harness/"):
                harness += 1
                continue
            if not path.startswith("test/"):
                continue
            if "_FIXTURE" in path:
                fixtures += 1
                continue
            if not path.endswith(".js"):
                unusual_names.append(path)
            if path.count("/") < 2:
                raise ValueError(f"unclassified input: {path}")
            row = case(path, source.extractfile(member).read())
            areas[path.split("/")[1]] += 1
            modes.update(row["modes"])
            phase = row.get("negative", {}).get("phase", "positive")
            phases[phase] += len(row["modes"])
            line = (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode()
            manifest.update(line)
            output.write(line)
    if notices:
        raise ValueError(f"missing Test262 notices: {sorted(notices)}")
    if not areas:
        raise ValueError("empty Test262 inventory")
    return {"files": sum(areas.values()), "areas": dict(areas), "modes": dict(modes),
            "variants": sum(modes.values()), "variants_by_phase": dict(phases),
            "fixtures": fixtures, "harness_files": harness, "index_sha256": manifest.hexdigest(),
            "nonstandard_names": unusual_names}


def main():
    pin = UPSTREAM["test262"]
    directory = ROOT / "build/corpus/test262"
    data = archive(pin, directory)
    with TemporaryDirectory(dir=directory) as stage:
        path = Path(stage) / "index.jsonl"
        with path.open("wb") as output:
            counts = index(data, pin, output)
        unit = next(item for item in INVENTORY["units"] if item["id"] == "javascript.test262")
        native = {"total": counts["variants"], "passed": 0, "failed": 0, "skipped": 0,
                  "unrun": counts["variants"]}
        print(json.dumps({"revision": pin["commit"], "inventory": counts, "native": native}))
        if counts != pin["inventory"] or native != unit["baseline"]["native"]:
            raise ValueError("Test262 inventory drift")
        path.replace(directory / "index.jsonl")


if __name__ == "__main__":
    main()
