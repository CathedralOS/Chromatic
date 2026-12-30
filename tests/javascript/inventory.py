"""Exercise the Test262 inventory with tiny in-memory archives."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import test262


PIN = {"commit": "a" * 40, "repository": test262.REPOSITORY}
SOURCE = b"/*---\ndescription: synthetic test\n---*/\nthrow new Error('must not execute')"


def bundle(*files):
    data = BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as writer:
        for path, contents in files:
            item = tarfile.TarInfo(f"test262-{PIN['commit']}/{path}")
            if contents is None:
                item.type = tarfile.SYMTYPE
                item.linkname = "untrusted"
                writer.addfile(item)
            else:
                item.size = len(contents)
                writer.addfile(item, BytesIO(contents))
    return data.getvalue()


class CorpusTests(unittest.TestCase):
    def test_archive_identity(self):
        data = bundle(("test/language/a.js", SOURCE))
        pin = dict(PIN, archive_sha256=sha256(data).hexdigest())
        with TemporaryDirectory() as work:
            directory = Path(work)
            with patch.object(test262, "urlopen", return_value=BytesIO(b"wrong")):
                with self.assertRaisesRegex(ValueError, "identity"):
                    test262.archive(pin, directory)
            self.assertEqual(list(directory.iterdir()), [])
            with patch.object(test262, "urlopen", return_value=BytesIO(data)) as fetch:
                self.assertEqual(test262.archive(pin, directory), data)
                self.assertEqual(test262.archive(pin, directory), data)
                fetch.assert_called_once()
                next(directory.iterdir()).write_bytes(b"corrupt")
                with self.assertRaisesRegex(ValueError, "identity"):
                    test262.archive(pin, directory)

    def test_notices(self):
        test = ("test/language/a.js", SOURCE)
        pin = dict(PIN, notices=[{"path": "LICENSE", "sha256": sha256(b"terms").hexdigest()}])
        with self.assertRaisesRegex(ValueError, "missing Test262"):
            test262.index(bundle(test), pin, BytesIO())
        with self.assertRaisesRegex(ValueError, "notice drift"):
            test262.index(bundle(("LICENSE", b"changed"), test), pin, BytesIO())
        counts = test262.index(bundle(("LICENSE", b"terms"), test), pin, BytesIO())
        self.assertEqual(counts["files"], 1)

    def test_modes(self):
        for flags, modes in [([], ["sloppy", "strict"]), (["async"], ["sloppy", "strict"]),
                             (["onlyStrict"], ["strict"]), (["noStrict"], ["sloppy"]),
                             (["raw"], ["raw"]), (["module", "async"], ["module"])]:
            self.assertEqual(test262.variants(flags), modes)
        with self.assertRaises(ValueError):
            test262.variants(["noStrict", "onlyStrict"])

    def test_counts(self):
        module = (b"/*---\nflags: [module]\nfeatures: [x]\nincludes: [a.js]\n"
                  b"negative:\n  phase: resolution\n  type: SyntaxError\n---*/\n")
        data = bundle(("test/language/a.js", SOURCE), ("test/staging/bjs", module),
                      ("test/language/x_FIXTURE.json", b"{}"), ("test/language/y_FIXTURE.js", b""),
                      ("harness/a.js", b""), ("tools/generator.js", b""))
        output = BytesIO()
        counts = test262.index(data, PIN, output)
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(counts["index_sha256"], sha256(output.getvalue()).hexdigest())
        self.assertEqual(counts["areas"], {"language": 1, "staging": 1})
        self.assertEqual(counts["variants_by_phase"], {"positive": 2, "resolution": 1})
        self.assertEqual(counts["nonstandard_names"], ["test/staging/bjs"])
        self.assertEqual((counts["files"], counts["variants"], counts["fixtures"], counts["harness_files"]),
                         (2, 3, 2, 1))
        self.assertEqual(rows[0]["sha256"], sha256(SOURCE).hexdigest())
        self.assertEqual(rows[1]["negative"]["type"], "SyntaxError")
        self.assertEqual(rows[1]["includes"], ["a.js"])

    def test_reject_malformed(self):
        sample = ("test/language/a.js", SOURCE)
        for data in [bundle(), bundle(sample, sample), bundle(("test/../a.js", SOURCE)),
                     bundle(("test/language/b.js", None)), bundle(("test/language/no.js", b"")),
                     bundle(("test/language/c.js", b"/*---\nflags: module\n---*/")),
                     bundle(("test/language/d.js", b"/*---\nnegative: {phase: link}\n---*/"))]:
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                test262.index(data, PIN, BytesIO())


if __name__ == "__main__":
    unittest.main()
