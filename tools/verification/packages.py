"""Resolve local source, inventory and test paths without loading the programs."""
from graphlib import TopologicalSorter
from pathlib import Path
import shlex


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
    "{chromatic_js_unicode}": "targets/javascript",
    "{chromatic_fixture}": "targets/fixture",
    "{chromatic_navigation}": "targets/navigation",
}
APPLICATIONS = (
    "tests/omega", "tests/omega/javascript",
    "targets/text", "targets/url", "targets/hosted", "targets/origin",
    "targets/origin_quic", "targets/quic", "targets/encoding", "targets/input",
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


def check_package_imports(root, package, paths, children=()):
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
                if any((package / target).resolve().is_relative_to(child.resolve()) for child in children):
                    raise ValueError(f"{location} imports a nested test program: {target}")


def check_packages(root):
    entries = sorted(root.glob("*.omg"))
    if entries != [root / "build.omg"]:
        raise ValueError(f"expected only build.omg at project root, found {[p.name for p in entries]}")
    check_package_imports(root, root, entries)
    check_subsystems(root / "source/subsystems")
    directories = (*PROVIDERS.values(), *APPLICATIONS)
    for directory in directories:
        require_file(root, f"{directory}/build.omg", "build plan")
        package = root / directory
        # Each nested build plan owns its imports relative to its own root.
        children = [root / other for other in directories if other.startswith(directory + "/")]
        paths = [path for path in sorted(package.rglob("*.omg"))
                 if not any(path.is_relative_to(child) for child in children)]
        if directory == "source":
            paths = [p for p in paths if not p.is_relative_to(package / "subsystems")]
        check_package_imports(root, package, paths, children)
