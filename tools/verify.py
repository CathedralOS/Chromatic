"""Run the Linux verification inventory, keeping native and reference steps distinct."""
import argparse
from graphlib import TopologicalSorter
from hashlib import sha256
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from time import monotonic

if __package__:
    from .verification import guides, packages, python_imports
else:
    from verification import guides, packages, python_imports

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/inventory.json"


def checks():
    # Commands come from this reviewed catalogue. Never execute metadata or
    # pass command text to a shell. Run build-dependent tests in order.
    yield "build", "omega build build.omg </dev/null"
    yield "test262-index", "python3 -m tests.javascript.inventory -v"
    yield "test262-index", "python3 -m tests.javascript.test262"
    yield "test262-reference", "python3 -m tests.javascript.compile_tests -v"
    yield "test262-reference", "python3 -m tests.javascript.compile"
    yield "test262-native", "python3 -m tests.javascript.native_tests -v"
    yield "script-probe", "omega build --build-dir build/tests/script --profile script_probe tests/omega/javascript/build.omg </dev/null"
    yield "test262-native", "python3 -m tests.javascript.native"
    yield "test262-execution", "python3 -m tests.javascript.execution_tests -v"
    yield "completion-probe", "omega build --build-dir build/tests/script_value --profile script_value tests/omega/javascript/build.omg </dev/null"
    yield "test262-execution", "python3 -m tests.javascript.execution"
    yield "completion-reference", "python3 -m tests.javascript.primitives"
    yield "expression-reference", "python3 -m tests.javascript.expressions"
    yield "value-reference", "omega build --build-dir build/tests/values --profile value_probe tests/omega/javascript/build.omg </dev/null"
    yield "value-reference", "python3 -m tests.javascript.rounding"
    yield "value-reference", "python3 -m tests.javascript.remainders"
    yield "value-reference", "python3 -m tests.javascript.formatting"
    yield "value-reference", "python3 -m tests.javascript.values"
    yield "pattern-reference", "python3 -m tests.javascript.patterns"
    yield "parse-reductions", "python3 -m tests.javascript.reductions"
    yield "parse-reductions", "python3 -m tests.javascript.identifier_reference"
    yield "literal-reference", "omega build --build-dir build/tests/literals --profile literal_probe tests/omega/javascript/build.omg </dev/null"
    yield "literal-reference", "python3 -m tests.javascript.literals"
    yield "native", "python3 tests/verification/packages.py -v"
    yield "native", "python3 -m tests.verification.upstream -v"
    yield "native", "node --test tests/automation/native.test.mjs"
    yield "native", "python3 -m tests.benchmarks.measure --backend native --repeats 1"
    yield "native", "python3 -m tests.automation.session -v"
    yield "native", "python3 -m tests.rendering.paint -v"
    for test in ("tree_runner", "document_modes"):
        yield "native", f"python3 -m tests.html.{test} -v"
    yield "native", "python3 -m tests.html.trees --backend native"
    yield "native", "python3 -m tests.html.trees --backend native --check-baseline"
    yield "native", "python3 -m tests.rendering.reftests -v"
    yield "native", "python3 -m tests.html.html5lib"
    yield "native", "python3 -m tests.html.tags --corpus"
    yield "native", "python3 -m tests.rendering.text.ahem_font"
    yield "native", "python3 -m tests.rendering.text.ahem --backend native"
    yield "native", "python3 -m tests.rendering.text.ahem_tests -v"
    yield "native", "omega build --build-dir build/tests/outline-unit --profile outline source/build.omg </dev/null"
    yield "native", "build/tests/outline-unit/outline_tests </dev/null"
    yield "native", "omega run --profile outline source/build.omg </dev/null"
    for directory, profile, binary in (
        ("prescan", "prescan", "build/tests/prescan/prescan_tests"),
        ("stack", "default", "./build/tests/stack/stack_tests"),
        ("accessibility", "semantics", "build/tests/accessibility/semantics"),
        ("control-row", "control_row", "build/tests/control-row/control_row"),
        ("ahem-css", "ahem_css", "build/tests/ahem-css/ahem_css_tests"),
        ("ink", "ink", "build/tests/ink/ink_tests"),
        ("scan", "scan", "build/tests/scan/scan_tests"),
        ("glyphs", "glyph", "build/tests/glyphs/glyph_tests"),
        ("lines", "lines", "build/tests/lines/lines_tests"),
        ("opaque", "opaque", "build/tests/opaque/opaque_tests"),
        ("params", "params", "build/tests/params/params_tests"),
        ("ipv6", "ipv6", "build/tests/ipv6/ipv6_tests"),
        ("ipv4", "ipv4", "build/tests/ipv4/ipv4_tests"),
        ("authority", "authority", "build/tests/authority/authority_tests"),
        ("components", "component", "build/tests/components/component_tests"),
        ("rgb", "rgb", "build/tests/rgb/rgb_tests"),
        ("selectors", "selector", "build/tests/selectors/selector_tests"),
        ("query", "query", "build/tests/query/query_tests"),
        ("edit", "edit", "build/tests/edit/edit_tests"),
        ("raster", "raster", "build/tests/raster/raster_tests"),
    ):
        yield "native", f"omega build --build-dir build/tests/{directory} --profile {profile} tests/omega/build.omg </dev/null"
        yield "native", f"{binary} </dev/null"
        yield "native", f"omega run --profile {profile} tests/omega/build.omg </dev/null"
    for profile in ("lexical", "syntax", "parser", "expressions", "calls", "expression_tree", "primitives", "evaluation", "coercion", "format", "statements", "patterns", "pattern_escapes"):
        plan = "tests/omega/javascript/build.omg"
        yield "native", f"omega build --build-dir build/tests/{profile} --profile {profile} {plan} </dev/null"
        yield "native", f"build/tests/{profile}/{profile}_tests </dev/null"
        yield "native", f"omega run --profile {profile} {plan} </dev/null"
    yield "native", "omega build --build-dir build/targets/url targets/url/build.omg </dev/null"
    yield "native", "python3 -m tests.url.protocol -v"
    for backend in ("native", "psi"):
        yield "native", f"python3 -m tests.url.constructors --backend {backend} --check-baseline"
        yield "native", f"python3 -m tests.url.idna --backend {backend} --check-baseline"
    for directory, profile, test in (("colors", "color", "-m tests.css.colors"),
                                     ("png", "png", "-m tests.rendering.encoder -v"),
                                     ("png_decode", "png_decode", "-m tests.rendering.png_decode -v"),
                                     ("jpeg_decode", "jpeg_decode", "-m tests.rendering.jpeg_decode -v"),
                                     ("gif_decode", "gif_decode", "-m tests.rendering.gif_decode -v")):
        yield "native", f"omega build --build-dir build/tests/{directory} --profile {profile} tests/omega/build.omg </dev/null"
        yield "native", f"python3 {test}"
    yield "native", "python3 -m tests.rendering.boxes -v"
    yield "native", "python3 -m tests.css.styles -v"
    yield "native", "python3 -m tests.css.sheets -v"
    yield "native", "python3 -m tests.html.dom -v"
    yield "native", "python3 -m tests.html.tags -v"
    yield "native", "python3 -m tests.html.stream -v"
    yield "native", "python3 -m tests.html.tokens -v"
    yield "native", "python3 -m tests.css.queries -v"
    yield "native", "python3 -m tests.css.selectors --backend native --check-baseline"
    yield "icu", "omega build --build-dir build/targets/icu --profile icu targets/url/build.omg </dev/null"
    yield "icu", "build/targets/icu/icu_tests </dev/null"
    yield "icu", "omega build --build-dir build/targets/url-icu --profile url_icu targets/url/build.omg </dev/null"
    yield "icu", "python3 -m tests.url.international -v"
    yield "icu", "python3 -m tests.url.constructors --backend icu --check-baseline"
    yield "icu", "python3 -m tests.url.idna --backend icu --check-baseline"
    yield "coverage", "omega build --build-dir build/targets/coverage --profile coverage targets/text/build.omg </dev/null"
    yield "coverage", "python3 -m tests.rendering.text.coverage"
    yield "outlines", "omega build --build-dir build/targets/outlines --profile outlines targets/text/build.omg </dev/null"
    yield "outlines", "python3 -m tests.rendering.text.outlines"
    yield "latin", "omega build --build-dir build/targets/latin targets/text/build.omg </dev/null"
    yield "latin", "python3 -m tests.rendering.text.latin --backend native"
    yield "latin", "node --test tests/rendering/text/latin_session.mjs"
    yield "latin-reference", "python3 -m tests.rendering.text.latin --backend chromium"
    yield "latin-reference", "node --test tests/rendering/text/latin_session_blink.mjs"
    yield "latin-pixels", "python3 -m tests.rendering.text.latin_pixels"
    yield "latin-pixels-reference", "python3 -m tests.rendering.text.latin_blink"
    yield "shaping", "omega build --build-dir build/targets/shaping --profile shaping targets/text/build.omg </dev/null"
    yield "shaping", "python3 -m tests.rendering.text.shaping"
    yield "shaping-reference", "python3 -m tests.rendering.text.shaping_blink"
    yield "shaping-reference", "python3 -m tests.rendering.text.wrap_blink"
    yield "input-unicode", "omega build --build-dir build/targets/input targets/input/build.omg </dev/null"
    yield "input-unicode", "python3 -m tests.automation.graphemes"
    yield "input-unicode", "omega build --build-dir build/targets/editor --profile editor --compare-tests targets/input/build.omg </dev/null"
    yield "input-unicode", "omega build --build-dir build/targets/input-session targets/input/browser_build.omg </dev/null"
    yield "input-unicode", "node --test tests/automation/unicode/native.test.mjs"
    yield "input-unicode-reference", "node --test tests/automation/unicode/reference.test.mjs"
    yield "javascript-unicode", "omega build --build-dir build/targets/javascript --compare-tests targets/javascript/build.omg </dev/null"
    yield "encoding", "omega build --build-dir build/targets/encoding targets/encoding/build.omg </dev/null"
    yield "encoding", "python3 -m tests.encoding.document -v"
    yield "encoding-reference", "python3 -m tests.encoding.blink --check-baseline"
    yield "hosted", "omega build --build-dir build/targets/hosted targets/hosted/build.omg </dev/null"
    yield "hosted", "python3 tests/hosted.py -v"
    yield "hosted", "omega build --build-dir build/targets/origin targets/origin/build.omg </dev/null"
    yield "hosted", "python3 tests/origin.py -v"
    yield "hosted", "python3 tests/origin_cors.py -v"
    yield "hosted", "python3 tests/origin_transfer.py -v"
    yield "hosted", "python3 tests/event_source.py -v"
    yield "dnssec", "omega build --build-dir build/targets/origin_dnssec --profile dnssec targets/origin/build.omg </dev/null"
    yield "dnssec", "python3 tests/origin_dnssec.py -v"
    yield "quic", "omega build --build-dir build/targets/quic targets/quic/build.omg </dev/null"
    yield "quic-origin", "omega build --build-dir build/targets/origin_quic targets/origin_quic/build.omg </dev/null"
    yield "quic", "python3 tests/quic.py -v"
    yield "quic-grants", "node tests/origin_grant.mjs"
    yield "quic-selection", "omega build --build-dir build/targets/origin_selection --profile selection targets/origin_quic/build.omg </dev/null"
    yield "quic-selection", "python3 tests/quic_selection.py -v"
    yield "quic-events", "python3 tests/events_http3.py -v"
    yield "quic-socket", "python3 tests/socket_http3.py -v"
    yield "quic-dnssec", "omega build --build-dir build/targets/origin_quic_dnssec --profile dnssec targets/origin_quic/build.omg </dev/null"
    yield "quic-dnssec", "python3 tests/origin_quic_dnssec.py -v"
    yield "quic-doq", "omega build --build-dir build/targets/origin_quic_doq --profile doq targets/origin_quic/build.omg </dev/null"
    yield "quic-doq", "python3 tests/origin_doq.py -v"
    yield "gecko-reference", "python3 -m tests.css.query_gecko"
    yield "gecko-reference", "python3 -m tests.reference.focus -v"
    yield "reference", "python3 -m tests.css.query_blink -v"
    yield "reference", "python3 -m tests.css.selectors --backend chromium --check-baseline"
    yield "reference", "python3 -m tests.rendering.text.ahem --backend chromium"
    yield "reference", "python3 -m tests.url.file_urls"
    yield "reference", "python3 -m tests.url.constructors --backend node"
    yield "reference", "python3 -m tests.url.constructors --backend chromium --check-baseline"
    for backend in ("node", "chromium"):
        yield "reference", f"python3 -m tests.url.idna --backend {backend} --check-baseline"
    yield "reference", "node --test tests/automation/agent.test.mjs tests/automation/native.test.mjs"
    yield "reference", "node --test tests/reference/chromium.test.mjs tests/reference/session.test.mjs tests/reference/trees.test.mjs"
    yield "reference", "node --test tests/reference/newlines.test.mjs"
    yield "reference", "python3 -m tests.benchmarks.measure --repeats 1"
    yield "reference", "python3 -m tests.rendering.reftests --compare-chromium -v"
    yield "reference", "python3 -m tests.html.trees --backend chromium --check-baseline"
    yield "reference", "python3 -m tests.html.blink -v"
    yield "reference", "python3 -m tests.css.style_blink -v"
    yield "reference", "python3 -m tests.rendering.box_blink -v"
    yield "reference", "python3 -m tests.automation.control_bounds -v"
    yield "reference", "python3 -m tests.rendering.paint_blink -v"
    yield "reference", "python3 -m tests.css.sheet_blink -v"


def validate(inventory):
    guides.check_guides(ROOT)
    packages.check_packages(ROOT)
    python_imports.check_imports(ROOT / "tests")
    units = inventory["units"]
    dependencies = {unit["id"]: set(unit["requires"]) for unit in units}
    if not units or len(units) != len(dependencies):
        raise ValueError("empty inventory or duplicate unit IDs")
    missing = set().union(*dependencies.values()) - dependencies.keys()
    if missing:
        raise ValueError(f"unknown dependencies {sorted(missing)}")
    tuple(TopologicalSorter(dependencies).static_order())
    declared = set()
    for unit in units:
        if unit["status"] != "planned" and not unit.get("tests"):
            raise ValueError(f"missing test inventory for {unit['id']}")
        declared.update(unit.get("tests", []))
        packages.check_unit_files(ROOT, unit)
    catalog = [command for group, command in checks() if group != "build"]
    packages.check_node_entries(ROOT, catalog)
    for command in catalog:
        packages.check_python_entry(ROOT, command)
    if len(set(catalog)) != len(catalog) or set(catalog) != declared:
        raise ValueError(f"verification catalogue drift {sorted(declared.symmetric_difference(catalog))}")


def arguments(command):
    return shlex.split(command.removesuffix(" </dev/null"))


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def check_dependencies(suite, upstream):
    # Fixed sibling paths match the optional build plans. Never fetch a dependency or
    # choose a path from metadata. Check before running either build plan.
    siblings = {"quic-selection": ("Network", "Cryptography"),
                "quic-events": ("Network", "Cryptography"),
                "quic-socket": ("Network", "Cryptography"),
                "quic-doq": ("Network", "Cryptography"), "quic-dnssec": ("Network", "Cryptography"), "dnssec": ("Network", "Cryptography"),
                "quic": ("Network", "Cryptography"), "hosted": ("Network", "Cryptography"), "encoding": ("Strings",),
                "encoding-reference": ("Strings",), "javascript-unicode": ("Strings",),
                "input-unicode": ("Strings",), "input-unicode-reference": ("Strings",)}
    for name in siblings.get(suite, ()):
        path = ROOT.parent / name
        pin = upstream[name.lower()]["commit"]
        if not (path / ".git").exists() or git("-C", str(path), "rev-parse", "HEAD") != pin:
            raise ValueError(f"{suite} requires {path} at {pin}")
        if git("-C", str(path), "status", "--porcelain", "--untracked-files=all"):
            raise ValueError(f"{suite} requires a clean checkout at {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=(
        "input-unicode", "input-unicode-reference", "javascript-unicode", "unicode-identifiers", "encoding", "encoding-reference", "gecko-reference", "parse-reductions",
        "literal-reference", "numeric-reference", "expression-reference", "value-reference", "completion-reference", "pattern-reference",
        "test262-index", "test262-reference", "test262-native", "test262-execution",
        "native", "icu", "reference", "all", "hosted", "dnssec", "quic", "quic-socket", "quic-events", "quic-selection", "quic-dnssec", "quic-doq", "shaping", "shaping-reference",
        "outlines", "coverage", "latin", "latin-reference", "latin-pixels", "latin-pixels-reference",
    ))
    parser.add_argument("--list", action="store_true", help="audit coverage and list selected commands")
    args = parser.parse_args()
    if args.suite == "unicode-identifiers":
        args.suite = "javascript-unicode"
    data = json.loads(INVENTORY.read_bytes())
    validate(data)
    # Only explicit hosted transport profiles may launch a network target.
    selected = {args.suite}
    if args.suite == "numeric-reference":
        selected.add("literal-reference")
    if args.suite in ("test262-reference", "test262-native", "test262-execution"):
        selected.add("test262-index")
    if args.suite in ("test262-execution", "completion-reference"):
        selected.add("completion-probe")
    if args.suite in ("test262-native", "expression-reference", "pattern-reference"):
        selected.add("script-probe")
    if args.suite == "latin-pixels-reference":
        selected.add("latin-pixels")
    if args.suite == "latin-reference" or "latin-pixels" in selected:
        selected.add("latin")
    if args.suite == "input-unicode-reference":
        selected.add("input-unicode")
    if args.suite == "encoding-reference":
        selected.add("encoding")
    if args.suite == "shaping-reference":
        selected.add("shaping")
    if args.suite == "all":
        selected = {"build", "native", "icu", "reference"}
    if selected & {"native", "reference", "gecko-reference", "hosted", "dnssec", "quic", "quic-socket", "quic-events", "quic-selection", "quic-dnssec", "quic-doq", "encoding"}:
        selected.add("build")
    if selected & {"quic-socket", "quic-events", "quic-selection"}:
        selected.add("quic-grants")
    if selected & {"quic", "quic-socket", "quic-events", "quic-selection"}:
        selected.add("quic-origin")
    steps = [{"group": group, "argv": arguments(command), "status": "unrun"}
             for group, command in checks() if group in selected]
    if args.list:
        for step in steps:
            print(step["group"], shlex.join(step["argv"]))
        return 0

    try:
        check_dependencies(args.suite, data["upstream"])
    except (ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    compiler = shutil.which("omega")
    if not compiler:
        parser.error("omega is required on PATH, see README.md")
    (ROOT / "build").mkdir(exist_ok=True)
    output = Path(mkdtemp(dir=ROOT / "build", prefix=f"verify-{args.suite}-"))
    print(f"Writing logs to {output}", flush=True)
    report = {
        "suite": args.suite, "revision": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain")), "inventory_sha256": digest(INVENTORY),
        "pins": {name: record["commit"] for name, record in data["upstream"].items() if "commit" in record},
        "omega_sha256": digest(compiler), "steps": steps,
    }

    if selected & {"gecko-reference", "parse-reductions", "literal-reference", "expression-reference", "value-reference", "completion-reference", "pattern-reference"}:
        report["gecko"] = data["upstream"]["gecko"]

    if selected & {"shaping", "latin"}:
        report["shaping_inputs"] = data["upstream"]["latin_shaping"]["sha256"]

    if selected & {"outlines", "coverage"}:
        pins = data["upstream"]["latin_shaping"]["sha256"]
        report["outline_inputs"] = {name: pins[name] for name in ("DejaVuSans.ttf", "libcrypto.so.3")}
        report["fonttools"] = data["upstream"]["fonttools"]["version"]

    if "latin-pixels" in selected:
        report["fonttools"] = data["upstream"]["fonttools"]["version"]
    if selected & {"coverage", "latin-pixels"}:
        report["numpy"] = data["upstream"]["numpy"]["version"]

    def save():
        report["commands"] = {status: sum(s["status"] == status for s in steps)
                              for status in ("passed", "failed", "unrun")}
        temp = output / "report.tmp"
        temp.write_text(json.dumps(report, indent=2) + "\n")
        temp.replace(output / "report.json")

    save()
    for number, step in enumerate(steps, 1):
        log = output / f"{number:02d}.log"
        print(f"[{number}/{len(steps)}] {shlex.join(step['argv'])}", flush=True)
        started = monotonic()
        with log.open("wb") as stream:
            try:
                result = subprocess.run(step["argv"], cwd=ROOT, stdin=subprocess.DEVNULL,
                                        stdout=stream, stderr=subprocess.STDOUT)
                code = result.returncode
            except OSError as exc:
                stream.write(str(exc).encode())
                code = 127
        step.update(log=log.name, seconds=round(monotonic() - started, 3),
                    exit_code=code, status="passed" if code == 0 else "failed")
        if step["group"] == "build" and code == 0:
            report["binary_sha256"] = digest(ROOT / "build/chromatic")
        if step["group"] == "script-probe" and step["argv"][:2] == ["omega", "build"] and code == 0:
            report["script_probe_sha256"] = digest(ROOT / "build/tests/script/script_probe")
        if step["group"] == "encoding" and step["argv"][:2] == ["omega", "build"] and code == 0:
            report["encoding_sha256"] = digest(ROOT / "build/targets/encoding/encoded_document")
        if step["group"] == "latin" and step["argv"][:2] == ["omega", "build"] and code == 0:
            report["latin_sha256"] = digest(ROOT / "build/targets/latin/latin_document")
        if step["group"] == "shaping" and step["argv"][:2] == ["omega", "build"] and code == 0:
            report["shaping_sha256"] = digest(ROOT / "build/targets/shaping/shape")
        if step["group"] == "outlines" and step["argv"][:2] == ["omega", "build"] and code == 0:
            report["outlines_sha256"] = digest(ROOT / "build/targets/outlines/outline_probe")
        if step["group"] == "coverage" and step["argv"][:2] == ["omega", "build"] and code == 0:
            report["coverage_sha256"] = digest(ROOT / "build/targets/coverage/coverage_probe")
        save()
        if code:
            print(f"Failed, see {log}", file=sys.stderr)
            if step["argv"][:2] == ["omega", "build"]:
                break
    print(json.dumps(report["commands"]))
    return int(report["commands"]["passed"] != len(steps))


if __name__ == "__main__":
    raise SystemExit(main())
