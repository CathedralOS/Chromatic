"""Exercise package moves without changing the working tree."""
from graphlib import CycleError
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from verification.guides import check_guides
from verification.python_imports import check_imports
from verification.packages import (
    APPLICATIONS, PROVIDERS, check_node_entries, check_packages, check_python_entry,
    check_subsystems, check_unit_files,
)


class PackageTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.engine = self.root / "source/subsystems"
        self.user = self.engine / "css/selectors.omg"
        self.module = self.engine / "dom/traversal.omg"
        self.module.parent.mkdir(parents=True)
        self.user.parent.mkdir()
        self.module.touch()
        self.user.write_text("use subsystems/dom/traversal.omg as links;\n")

    def test_guide_links(self):
        (self.root / "README.md").write_text("[engine](source/subsystems/) [local](#intro)\n")
        docs = self.root / "docs"
        docs.mkdir()
        guide = docs / "engine guide.md"
        guide.write_text(
            "See [`traversal`](../source/subsystems/dom/traversal.omg#walk)\n"
            "[external](https://example.invalid/missing) `[literal](example)`\n"
            "````md\n[example](missing)\n```\n[still literal](missing)\n````\n"
        )
        tool = self.root / "tools/probe"
        tool.mkdir(parents=True)
        (tool / "README.md").write_text("[guide](../../docs/engine%20guide.md)")
        check_guides(self.root)
        self.module.rename(self.module.with_name("walk.omg"))
        with self.assertRaisesRegex(ValueError, "engine guide.md:1.*dom/traversal.omg"):
            check_guides(self.root)
        guide.unlink()
        with self.assertRaisesRegex(ValueError, "probe/README.md:1.*engine guide.md"):
            check_guides(self.root)

    def test_guide_escape(self):
        readme = self.root / "README.md"
        (self.root / "escape").symlink_to(self.root.parent, target_is_directory=True)
        for target in ("../", "escape/", "%2e%2e/", self.module.as_posix()):
            readme.write_text(f"\n[bad]({target})")
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "README.md:2"):
                check_guides(self.root)

    def test_python_entry_points(self):
        suite = self.root / "tests/url"
        suite.mkdir(parents=True)
        module = suite / "cases.py"
        module.write_text("raise AssertionError('must not execute')\n")
        for command in ("python3 -m tests.url.cases -v", "python3 tests/url/cases.py --backend native"):
            check_python_entry(self.root, command)
            module.rename(suite / "moved.py")
            with self.assertRaisesRegex(ValueError, "tests/url/cases.py"):
                check_python_entry(self.root, command)
            (suite / "moved.py").rename(module)
        with self.assertRaisesRegex(ValueError, "invalid Python test module"):
            check_python_entry(self.root, "python3 -m tests..url.cases")
        with self.assertRaisesRegex(ValueError, "tests/url/__main__.py"):
            check_python_entry(self.root, "python3 -m tests.url")
        (suite / "__main__.py").touch()
        check_python_entry(self.root, "python3 -m tests.url")

    def test_direct_script_sibling_imports(self):
        suite = self.root / "tests"
        suite.mkdir()
        helper = suite / "session.py"
        helper.write_text("raise AssertionError('must not execute')\n")
        script = suite / "control_bounds.py"
        script.write_text("import os, sys\nfrom h2.config import H2Configuration\nfrom session import exact\n")
        check_imports(suite)
        helper.unlink()
        with self.assertRaisesRegex(ValueError, r"control_bounds.py:3.*session.py"):
            check_imports(suite)

    def test_direct_script_dotted_imports(self):
        suite = self.root / "tests"
        folder = suite / "rendering"
        folder.mkdir(parents=True)
        script = suite / "measure.py"
        script.write_text("def probe():\n    import json, rendering.png as image\n")
        helper = folder / "png.py"
        helper.touch()
        check_imports(suite)
        helper.rename(folder / "decoder.py")
        with self.assertRaisesRegex(ValueError, r"measure.py:2.*rendering/png.py"):
            check_imports(suite)

    def test_relative_imports(self):
        suite = self.root / "tests"
        cases = suite / "html"
        cases.mkdir(parents=True)
        helper = suite / "corpus.py"
        helper.write_text("raise AssertionError('must not execute')\n")
        user = cases / "trees.py"
        user.write_text("def read():\n    from ..corpus import ROOT\nfrom . import rows as fixtures\n")
        rows = cases / "rows.py"
        rows.touch()
        check_imports(suite)
        rows.rename(cases / "renamed.py")
        with self.assertRaisesRegex(ValueError, r"html/trees.py:3.*html/rows.py"):
            check_imports(suite)
        user.write_text("from .. import corpus\nfrom ..html.renamed import case\n")
        check_imports(suite)
        helper.unlink()
        with self.assertRaisesRegex(ValueError, r"html/trees.py:1.*corpus.py"):
            check_imports(suite)

    def test_relative_package_exports(self):
        suite = self.root / "tests"
        package = suite / "rendering"
        package.mkdir(parents=True)
        init = package / "__init__.py"
        init.write_text("from optional import decoder as read\nDOCTYPE = 'html'\n")
        (package / "paint.py").write_text("from . import DOCTYPE, read\n")
        check_imports(suite)
        init.write_text("DOCTYPE = 'html'\n")
        with self.assertRaisesRegex(ValueError, r"rendering/paint.py:1.*read.py"):
            check_imports(suite)

    def test_relative_import_boundaries(self):
        suite = self.root / "tests"
        suite.mkdir()
        user = suite / "cases.py"
        user.write_text("from ..tools import secret\n")
        with self.assertRaisesRegex(ValueError, "cases.py:1.*leaves tests"):
            check_imports(suite)
        user.write_text("from .helper import sample\n")
        (suite / "helper.py").symlink_to(self.module)
        with self.assertRaisesRegex(ValueError, "helper.py"):
            check_imports(suite)
        user.write_text("from . import\n")
        with self.assertRaisesRegex(ValueError, "cases.py:1"):
            check_imports(suite)

    def test_node_entry_points(self):
        suite = self.root / "tests/reference"
        suite.mkdir(parents=True)
        session = suite / "session.test.mjs"
        session.write_text("throw Error('must not execute')")
        capture = suite / "capture.test.mjs"
        capture.touch()
        command = "node --test tests/reference/session.test.mjs tests/reference/capture.test.mjs"
        check_node_entries(self.root, [command])
        with self.assertRaisesRegex(ValueError, "unregistered Node test.*capture"):
            check_node_entries(self.root, ["node --test tests/reference/session.test.mjs"])
        capture.unlink()
        with self.assertRaisesRegex(ValueError, "missing local file.*capture"):
            check_node_entries(self.root, [command])
        with self.assertRaisesRegex(ValueError, "expected Node test files"):
            check_node_entries(self.root, ["node --test"])

    def test_node_driver_boundary(self):
        tools = self.root / "tools"
        tools.mkdir()
        (tools / "driver.test.mjs").touch()
        with self.assertRaisesRegex(ValueError, "unregistered Node test"):
            check_node_entries(self.root, [])
        with self.assertRaisesRegex(ValueError, "place Node tests under tests/"):
            check_node_entries(self.root, ["node --test tools/driver.test.mjs"])

    def test_moved_module(self):
        check_subsystems(self.engine)
        self.module.rename(self.module.with_name("walk.omg"))
        with self.assertRaisesRegex(ValueError, r"css/selectors.omg:1.*dom/traversal.omg"):
            check_subsystems(self.engine)
        self.user.write_text("use subsystems/dom/walk.omg as links;\n")
        check_subsystems(self.engine)

    def test_cycle(self):
        self.module.write_text("use subsystems/css/selectors.omg;\n")
        with self.assertRaises(CycleError):
            check_subsystems(self.engine)

    def test_boundary(self):
        for target in ("application/main.omg", "subsystems/../application/main.omg",
                       "{chromatic_engine}/subsystems/dom/traversal.omg"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.user.write_text(f"use {target};\n")
                check_subsystems(self.engine)
        self.user.write_text("use {omega}/language/core/collections/slice.omg;\n"
                             "use {system}/virtual_memory/dynamic_buffer.omg as buffer;\n")
        check_subsystems(self.engine)

    def packages(self):
        for folder in (*APPLICATIONS, *PROVIDERS.values()):
            package = self.root / folder
            package.mkdir(parents=True, exist_ok=True)
            (package / "build.omg").touch()
        (self.root / "build.omg").write_text("use {chromatic_engine}/subsystems/dom/traversal.omg;\n")

    def test_optional_profile_imports(self):
        self.packages()
        package = self.root / "targets/hosted"
        user = package / "response.omg"
        user.write_text("use {network_hosted_http}/client.omg;\n"
                        "use {chromatic_navigation}/sheets.omg as sheets;\n"
                        "use request.omg;\n")
        module = self.root / "targets/navigation/sheets.omg"
        module.touch()
        (package / "request.omg").touch()
        check_packages(self.root)
        module.rename(package / "sheets.omg")
        with self.assertRaisesRegex(ValueError, "hosted/response.omg:2.*sheets.omg"):
            check_packages(self.root)
        (package / "sheets.omg").rename(module)
        (package / "request.omg").unlink()
        with self.assertRaisesRegex(ValueError, "hosted/response.omg:3.*request.omg"):
            check_packages(self.root)

    def test_application_and_test_imports(self):
        self.packages()
        source = self.root / "source/application"
        source.mkdir()
        app = source / "main.omg"
        app.write_text("use subsystems/css/selectors.omg;\n")
        probe = self.root / "tests/omega/probe.omg"
        probe.write_text("use {chromatic_engine}/application/main.omg;\n")
        check_packages(self.root)
        app.write_text("use subsystems/css/missing.omg;\n")
        with self.assertRaisesRegex(ValueError, "application/main.omg:1.*css/missing.omg"):
            check_packages(self.root)
        app.unlink()
        with self.assertRaisesRegex(ValueError, "tests/omega/probe.omg:1.*application/main.omg"):
            check_packages(self.root)

    def test_nested_test_program(self):
        self.packages()
        tests = self.root / "tests/omega"
        script = tests / "javascript/script.omg"
        script.touch()
        plan = script.with_name("build.omg")
        plan.write_text("use script.omg;\n")
        check_packages(self.root)
        (tests / "build.omg").write_text("use javascript/script.omg;\n")
        with self.assertRaisesRegex(ValueError, "nested test program.*script.omg"):
            check_packages(self.root)
        (tests / "build.omg").write_text("")
        script.rename(tests / "script.omg")
        with self.assertRaisesRegex(ValueError, "javascript/build.omg:1.*script.omg"):
            check_packages(self.root)

    def test_invalid_import_components(self):
        for name in ("subsystems/./dom", "subsystems//dom", "{system}/../dom"):
            self.user.write_text(f"use {name}/traversal.omg;\n")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "invalid import path"):
                check_subsystems(self.engine)

    def test_named_inventory_file(self):
        unit = {"id": "css.example", "traversal": "source/subsystems/dom/traversal.omg",
                "chromium": "tools/reference.cc",
                "tests": ["python3 tests/example.py"]}
        check_unit_files(self.root, unit)
        self.module.unlink()
        with self.assertRaisesRegex(ValueError, r"css.example.traversal.*dom/traversal.omg"):
            check_unit_files(self.root, unit)

    def test_invalid_file_references(self):
        for value in ("source/subsystems", "source/../source/subsystems/dom/traversal.omg",
                      str(self.module), None, "missing.omg"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                check_unit_files(self.root, {"id": "example", "source": value})

    def test_provider_outside_engine(self):
        outside = self.root / "optional.omg"
        outside.touch()
        self.module.unlink()
        self.module.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "dom/traversal.omg"):
            check_subsystems(self.engine)


if __name__ == "__main__":
    unittest.main()
