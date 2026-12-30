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

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/inventory.json"


def checks():
    # Commands come from this reviewed catalogue. Never execute metadata or
    # pass command text to a shell. Run build-dependent tests in order.
    yield "build", "omega build build.omg </dev/null"
    yield "native", "python3 tests/verification/packages.py -v"
    yield "native", "python3 -m tests.verification.upstream -v"
    yield "native", "node --test tests/automation/native.test.mjs"
    yield "native", "python3 tests/measure.py --backend native --repeats 1"
    for test in ("session", "paint", "tree_runner", "document_modes"):
        yield "native", f"python3 tests/{test}.py -v"
    yield "native", "python3 tests/trees.py --backend native"
    yield "native", "python3 tests/trees.py --backend native --check-baseline"
    yield "native", "python3 tests/reftests.py -v"
    yield "native", "python3 tests/html5lib.py"
    yield "native", "python3 tests/tags.py --corpus"
    yield "native", "python3 tests/ahem_font.py"
    yield "native", "python3 tests/ahem.py --backend native"
    yield "native", "python3 tests/text.py -v"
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
    yield "native", "omega build --build-dir build/targets/url targets/url/build.omg </dev/null"
    yield "native", "python3 -m tests.url.protocol -v"
    for backend in ("native", "psi"):
        yield "native", f"python3 -m tests.url.constructors --backend {backend} --check-baseline"
        yield "native", f"python3 -m tests.url.idna --backend {backend} --check-baseline"
    for directory, profile, test in (("colors", "color", "-m tests.css.colors"),
                                     ("png", "png", "tests/encoder.py -v")):
        yield "native", f"omega build --build-dir build/tests/{directory} --profile {profile} tests/omega/build.omg </dev/null"
        yield "native", f"python3 {test}"
    yield "native", "python3 -m tests.rendering.boxes -v"
    yield "native", "python3 -m tests.css.styles -v"
    yield "native", "python3 -m tests.css.sheets -v"
    for test in ("dom", "tags", "input", "tokens"):
        yield "native", f"python3 tests/{test}.py -v"
    yield "native", "python3 -m tests.css.queries -v"
    yield "native", "python3 -m tests.css.selectors --backend native --check-baseline"
    yield "icu", "omega build --build-dir build/targets/icu --profile icu targets/url/build.omg </dev/null"
    yield "icu", "build/targets/icu/icu_tests </dev/null"
    yield "icu", "omega build --build-dir build/targets/url-icu --profile url_icu targets/url/build.omg </dev/null"
    yield "icu", "python3 -m tests.url.international -v"
    yield "icu", "python3 -m tests.url.constructors --backend icu --check-baseline"
    yield "icu", "python3 -m tests.url.idna --backend icu --check-baseline"
    yield "coverage", "omega build --build-dir build/targets/coverage --profile coverage targets/text/build.omg </dev/null"
    yield "coverage", "python3 tests/coverage.py"
    yield "outlines", "omega build --build-dir build/targets/outlines --profile outlines targets/text/build.omg </dev/null"
    yield "outlines", "python3 tests/outlines.py"
    yield "latin", "omega build --build-dir build/targets/latin targets/text/build.omg </dev/null"
    yield "latin", "python3 tests/latin.py --backend native"
    yield "latin", "node --test tests/latin_session.mjs"
    yield "latin-reference", "python3 tests/latin.py --backend chromium"
    yield "latin-reference", "node --test tests/latin_session_blink.mjs"
    yield "latin-pixels", "python3 tests/latin_pixels.py"
    yield "latin-pixels-reference", "python3 tests/latin_blink.py"
    yield "shaping", "omega build --build-dir build/targets/shaping --profile shaping targets/text/build.omg </dev/null"
    yield "shaping", "python3 tests/shaping.py"
    yield "shaping-reference", "python3 tests/shaping_blink.py"
    yield "shaping-reference", "python3 tests/wrap_blink.py"
    yield "encoding", "omega build --build-dir build/targets/encoding targets/encoding/build.omg </dev/null"
    yield "encoding", "python3 tests/encoding.py -v"
    yield "encoding-reference", "python3 tests/encoding_blink.py --check-baseline"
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
    yield "quic", "omega build --build-dir build/targets/origin_quic targets/origin_quic/build.omg </dev/null"
    yield "quic", "python3 tests/quic.py -v"
    yield "quic-dnssec", "omega build --build-dir build/targets/origin_quic_dnssec --profile dnssec targets/origin_quic/build.omg </dev/null"
    yield "quic-dnssec", "python3 tests/origin_quic_dnssec.py -v"
    yield "gecko-reference", "python3 -m tests.css.query_gecko"
    yield "reference", "python3 -m tests.css.query_blink -v"
    yield "reference", "python3 -m tests.css.selectors --backend chromium --check-baseline"
    yield "reference", "python3 tests/ahem.py --backend chromium"
    yield "reference", "python3 -m tests.url.file_urls"
    yield "reference", "python3 -m tests.url.constructors --backend node"
    yield "reference", "python3 -m tests.url.constructors --backend chromium --check-baseline"
    for backend in ("node", "chromium"):
        yield "reference", f"python3 -m tests.url.idna --backend {backend} --check-baseline"
    yield "reference", "node --test tests/automation/agent.test.mjs tests/automation/native.test.mjs"
    yield "reference", "node --test tests/reference/chromium.test.mjs tests/reference/session.test.mjs tests/reference/trees.test.mjs"
    yield "reference", "node --test tests/reference/newlines.test.mjs"
    yield "reference", "python3 tests/measure.py --repeats 1"
    yield "reference", "python3 tests/reftests.py --compare-chromium -v"
    yield "reference", "python3 tests/trees.py --backend chromium --check-baseline"
    yield "reference", "python3 tests/blink.py -v"
    yield "reference", "python3 -m tests.css.style_blink -v"
    yield "reference", "python3 -m tests.rendering.box_blink -v"
    yield "reference", "python3 tests/control_bounds.py -v"
    yield "reference", "python3 -m tests.rendering.paint_blink -v"
    yield "reference", "python3 -m tests.css.sheet_blink -v"


def require_file(root, value, owner):
    if not isinstance(value, str):
        raise ValueError(f"{owner} requires a file path")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"{owner} requires a relative path inside {root.name}: {value}")
    target = (root / path).resolve()
    if not target.is_relative_to(root.resolve()) or not target.is_file():
        raise ValueError(f"{owner} missing local file: {value}")


def check_unit_files(root, unit):
    # Keep established path fields mandatory when present. New named
    # implementation files also participate without a verifier change.
    fields = {"source", "diagnostic", "resolver", "restart", "origin", "bindings",
              "page", "native_transport", "framing", "transport"}
    prefixes = ("source/", "targets/", "tests/", "tools/", "docs/")
    for field, value in unit.items():
        if field == "chromium":  # Relative to the upstream reference checkout.
            continue
        if field in fields or (isinstance(value, str) and value.startswith(prefixes)):
            require_file(root, value, f"{unit['id']}.{field}")


def check_python_entry(root, command):
    # Check the reviewed catalogue without importing or executing tests.
    match shlex.split(command):
        case ["python3", "-m", module, *_]:
            parts = module.split(".")
            if not all(part.isidentifier() for part in parts):
                raise ValueError(f"invalid Python test module: {module}")
            path = "/".join(parts)
            entry = path + "/__main__.py" if (root / path).is_dir() else path + ".py"
            require_file(root, entry, command)
        case ["python3", script, *_]:
            require_file(root, script, command)


def check_node_entries(root, catalog):
    # Explicit files keep a partial suite from passing after a move.
    entries = set()
    for command in catalog:
        match shlex.split(command):
            case ["node", "--test", *files]:
                if not files:
                    raise ValueError("expected Node test files")
                for name in files:
                    require_file(root, name, command)
                    if not name.startswith("tests/") or not name.endswith(".mjs"):
                        raise ValueError(f"place Node tests under tests/: {name}")
                    entries.add(name)
    for folder in ("tools", "tests"):
        for path in sorted((root / folder).rglob("*.test.mjs")):
            name = path.relative_to(root).as_posix()
            if name not in entries:
                raise ValueError(f"unregistered Node test: {name}")


# A build plan can expose a package or just produce an executable.
# Keep the directory for each local provider next to its import name.
PROVIDERS = {
    "{chromatic_engine}": "source",
    "{chromatic_fixture}": "targets/fixture",
    "{chromatic_navigation}": "targets/navigation",
}
APPLICATIONS = (
    "tests/omega", "targets/text", "targets/url", "targets/hosted", "targets/origin",
    "targets/origin_quic", "targets/quic", "targets/encoding",
)


def omega_imports(path, relative):
    # Omega formats each use on a single line. Omega itself resolves
    # declarations, package visibility and capability grants.
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        words = line.split()
        if not words or words[0] != "use":
            continue
        owner = f"{relative}:{number}"
        if len(words) < 2:
            raise ValueError(f"{owner} expected a formatted use declaration")
        target = words[1].removesuffix(";")
        if any(part in ("", ".", "..") for part in target.split("/")):
            raise ValueError(f"{owner} invalid import path: {target}")
        yield owner, target


def check_subsystems(root):
    graph = TopologicalSorter()
    for path in sorted(root.rglob("*.omg")):
        relative = path.relative_to(root)
        if len(relative.parts) < 2:
            raise ValueError(f"place {relative} in a subsystem directory")
        require_file(root, relative.as_posix(), "subsystem")
        owner = relative.parts[0]
        for location, target in omega_imports(path, relative):
            if target.startswith(("{omega}/", "{system}/")):
                continue
            parts = target.split("/")
            if len(parts) < 3 or parts[0] != "subsystems":
                raise ValueError(f"{location} imports outside the engine subsystems: {target}")
            require_file(root, "/".join(parts[1:]), location)
            if parts[1] != owner:
                graph.add(owner, parts[1])
    graph.prepare()  # Reject cycles between subsystems.


def check_package_imports(root, package, paths):
    for path in paths:
        relative = path.relative_to(root)
        require_file(package, path.relative_to(package).as_posix(), "package")
        for location, target in omega_imports(path, relative):
            provider, _, module = target.partition("/")
            if provider in PROVIDERS:
                require_file(root / PROVIDERS[provider], module, location)
            elif provider.startswith("{") and provider.endswith("}"):
                # External packages can be absent in the offline checkout.
                continue
            else:
                require_file(package, target, location)


def check_packages(root):
    entries = sorted(root.glob("*.omg"))
    if entries != [root / "build.omg"]:
        raise ValueError(f"expected only build.omg at project root, found {[p.name for p in entries]}")
    check_package_imports(root, root, entries)
    check_subsystems(root / "source/subsystems")
    for directory in (*PROVIDERS.values(), *APPLICATIONS):
        require_file(root, f"{directory}/build.omg", "build plan")
        package = root / directory
        paths = sorted(package.rglob("*.omg"))
        if directory == "source":
            paths = [p for p in paths if not p.is_relative_to(package / "subsystems")]
        check_package_imports(root, package, paths)


def validate(inventory):
    check_packages(ROOT)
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
        check_unit_files(ROOT, unit)
    catalog = [command for group, command in checks() if group != "build"]
    check_node_entries(ROOT, catalog)
    for command in catalog:
        check_python_entry(ROOT, command)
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
    siblings = {"quic-dnssec": ("Network", "Cryptography"), "dnssec": ("Network", "Cryptography"),
                "quic": ("Network", "Cryptography"), "hosted": ("Network", "Cryptography"), "encoding": ("Strings",),
                "encoding-reference": ("Strings",)}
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
        "encoding", "encoding-reference", "gecko-reference",
        "native", "icu", "reference", "all", "hosted", "dnssec", "quic", "quic-dnssec", "shaping", "shaping-reference",
        "outlines", "coverage", "latin", "latin-reference", "latin-pixels", "latin-pixels-reference",
    ))
    parser.add_argument("--list", action="store_true", help="audit coverage and list selected commands")
    args = parser.parse_args()
    data = json.loads(INVENTORY.read_bytes())
    validate(data)
    # Only explicit hosted transport profiles may launch a network target.
    selected = {args.suite}
    if args.suite == "latin-pixels-reference":
        selected.add("latin-pixels")
    if args.suite == "latin-reference" or "latin-pixels" in selected:
        selected.add("latin")
    if args.suite == "encoding-reference":
        selected.add("encoding")
    if args.suite == "shaping-reference":
        selected.add("shaping")
    if args.suite == "all":
        selected = {"build", "native", "icu", "reference"}
    if selected & {"native", "reference", "gecko-reference", "hosted", "dnssec", "quic", "quic-dnssec", "encoding"}:
        selected.add("build")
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

    if "gecko-reference" in selected:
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
