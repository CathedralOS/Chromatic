"""Decode the pinned styles.mjs response for both CSS diagnostics."""
import json
from subprocess import PIPE, run


def capture(inputs, *, root, pin, queries):
    flags = ["--queries"] if queries else []
    result = run(["node", "tools/reference/styles.mjs", *flags], cwd=root,
                 input=json.dumps(inputs).encode(), stdout=PIPE, timeout=75, check=True)
    output = json.loads(result.stdout)
    if (output["backend"] != "chromium" or output["revision"] != "@" + pin["commit"]
            or output["version"].split("/")[1] != pin["version"]):
        raise ValueError("Chromium reference revision drift")
    return output["queries" if queries else "styles"]
