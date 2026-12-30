"""Compare the native CLI with a pinned, offline Firefox on trusted inputs."""
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from ..corpus import INVENTORY, UPSTREAM
from .foreign import mixed_attributes, mixed_controls, mixed_elements, mixed_language, mixed_links
from .form_cases import constraint_validation, radio_validation, required_controls
from .queries import query


def check_binary(executable, pin):
    for name in ("firefox", "libxul.so"):
        digest = sha256()
        with executable.with_name(name).open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != pin["sha256"][name]:
            raise ValueError(f"Firefox reference drift in {name}")


def observe(browser, fixture):
    page = browser.new_page(java_script_enabled=False, offline=True)
    try:
        page.set_content(fixture["html"])
        return page.evaluate("""selectors => {
            const nodes = Array.from(document.querySelectorAll('*'));
            return selectors.map(selector =>
                Array.from(document.querySelectorAll(selector), node => nodes.indexOf(node)));
        }""", fixture["selectors"])
    finally:
        page.close()


def main():
    pin = UPSTREAM["gecko"]
    if version("playwright") != pin["playwright"]:
        raise ValueError("Playwright version drift")
    unit = next(unit for unit in INVENTORY["units"] if unit["id"] == "compare.gecko_selectors")
    cases = mixed_elements() + mixed_attributes() + mixed_language() + mixed_links() + mixed_controls() + required_controls()
    cases.extend(constraint_validation())
    cases.extend(radio_validation())
    failures = []
    total = 0
    with sync_playwright() as manager:
        check_binary(Path(manager.firefox.executable_path), pin)
        browser = manager.firefox.launch(headless=True)
        try:
            if browser.version != pin["version"]:
                raise ValueError("Firefox version drift")
            for number, item in enumerate(cases, 1):
                rows = observe(browser, item)
                for selector, expected in zip(item["selectors"], rows, strict=True):
                    total += 1
                    actual = query(item["html"], selector)
                    if actual != expected:
                        failures.append({"document": number, "selector": selector,
                                         "native": actual, "firefox": expected})
        finally:
            browser.close()
    counts = {"documents": len(cases), "queries": total, "passed": total - len(failures),
              "failed": len(failures), "unrun": 0}
    print(json.dumps({"reference": "firefox", "version": pin["version"], **counts, "differences": failures}))
    # A change on either side of a known difference requires review.
    return int(failures != unit["differences"] or counts != unit["baseline"])


if __name__ == "__main__":
    raise SystemExit(main())
