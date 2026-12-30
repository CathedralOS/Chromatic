"""Compile trusted examples in the grammar selected by each offline probe."""
import json
from subprocess import PIPE, run

from ..corpus import ROOT, UPSTREAM


def capture(scripts):
    result = run(["node", "tools/reference/scripts.mjs"], cwd=ROOT, input=json.dumps(scripts).encode(),
                 stdout=PIPE, check=True, timeout=75)
    reply = json.loads(result.stdout)
    pin = UPSTREAM["chromium"]
    if (reply["backend"] != "chromium" or reply["revision"] != "@" + pin["commit"]
            or reply["version"].split("/")[-1] != pin["version"]):
        raise ValueError("Chromium reference drift")
    outcomes = reply["outcomes"]
    if (not isinstance(outcomes, list) or len(outcomes) != len(scripts)
            or any(value is not None and not isinstance(value, str) for value in outcomes)):
        raise ValueError("Invalid compile results")
    return outcomes


def compile_bodies(cases):
    from ..reference.firefox import firefox

    with firefox() as browser:
        page = browser.new_page(java_script_enabled=False, offline=True)
        return page.evaluate("""inputs => inputs.map(text => {
            try {
                new Function(text);
                return null;
            } catch (error) {
                return error.name;
            }
        })""", cases)
