"""Compare the native CLI with a pinned, offline Firefox on trusted inputs."""
import json

from ..reference.firefox import firefox
from ..corpus import INVENTORY, UPSTREAM
from .foreign import mixed_attributes, mixed_controls, mixed_elements, mixed_language, mixed_links
from .form_cases import constraint_validation, number_controls, placeholder_controls, radio_validation, required_controls
from .queries import query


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
    unit = next(unit for unit in INVENTORY["units"] if unit["id"] == "compare.gecko_selectors")
    cases = mixed_elements() + mixed_attributes() + mixed_language() + mixed_links() + mixed_controls() + required_controls()
    cases.extend(constraint_validation())
    cases.extend(radio_validation())
    cases.extend(placeholder_controls())
    cases.extend(number_controls())
    failures = []
    total = 0
    with firefox() as browser:
        for number, item in enumerate(cases, 1):
            rows = observe(browser, item)
            for selector, expected in zip(item["selectors"], rows, strict=True):
                total += 1
                actual = query(item["html"], selector)
                if actual != expected:
                    failures.append({"document": number, "selector": selector,
                                     "native": actual, "firefox": expected})
    counts = {"documents": len(cases), "queries": total, "passed": total - len(failures),
              "failed": len(failures), "unrun": 0}
    print(json.dumps({"reference": "firefox", "version": pin["version"], **counts, "differences": failures}))
    # A change on either side of a known difference requires review.
    return int(failures != unit["differences"] or counts != unit["baseline"])


if __name__ == "__main__":
    raise SystemExit(main())
