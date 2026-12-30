"""Exercise package moves without changing the working tree."""
from graphlib import CycleError
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from verify import check_node_entries, check_python_entry, check_subsystems, check_unit_files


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
