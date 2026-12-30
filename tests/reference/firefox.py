"""Share Firefox identity checks and process lifetime across offline probes."""
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

from playwright.sync_api import sync_playwright

from ..corpus import UPSTREAM


def check_binary(executable, pin):
    for name in ("firefox", "libxul.so"):
        digest = sha256()
        with executable.with_name(name).open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != pin["sha256"][name]:
            raise ValueError(f"Firefox reference drift in {name}")


@contextmanager
def firefox():
    pin = UPSTREAM["gecko"]
    if version("playwright") != pin["playwright"]:
        raise ValueError("Playwright version drift")
    with sync_playwright() as manager:
        check_binary(Path(manager.firefox.executable_path), pin)
        browser = manager.firefox.launch(headless=True)
        try:
            if browser.version != pin["version"]:
                raise ValueError("Firefox version drift")
            yield browser
        finally:
            browser.close()
