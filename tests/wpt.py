"""Fetch pinned WPT data only after selecting a suite from the inventory."""
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = json.loads((ROOT / "docs/inventory.json").read_bytes())
UPSTREAM = INVENTORY["upstream"]


def data_file(suite):
    pin = UPSTREAM["wpt"]
    path = suite["path"]
    cache = ROOT / "build" / f"wpt-{pin['commit']}-{Path(path).name}"
    if cache.exists():
        data = cache.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/web-platform-tests/wpt/{pin['commit']}/{path}"
        with urlopen(url, timeout=30) as response:
            data = response.read()
    if sha256(data).hexdigest() != suite["sha256"]:
        raise ValueError(f"WPT checksum mismatch, inspect {cache}")
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
    return data
