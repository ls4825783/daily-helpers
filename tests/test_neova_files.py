import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import neova_files


DAY = date(2026, 4, 11)
FILE_1 = """\
Daily upload quest
Date: 2026-04-11

Morning note for today's upload quest.
This is local file 1 of 3.
"""
FILE_2 = """\
Daily upload quest
Date: 2026-04-11

Midday note for today's upload quest.
This is local file 2 of 3.
"""
FILE_3 = """\
Daily upload quest
Date: 2026-04-11

Evening note for today's upload quest.
This is local file 3 of 3.
"""


class NeovaFilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_creates_three_dated_notes(self):
        paths = neova_files.create_quest_notes(DAY, self.root)
        self.assertEqual(
            [path.name for path in paths],
            ["01-upload-note.txt", "02-upload-note.txt", "03-upload-note.txt"],
        )
        self.assertEqual(paths[0].parent, self.root / "2026-04-11")
        bodies = [path.read_text(encoding="utf-8") for path in paths]
        self.assertEqual(bodies, [FILE_1, FILE_2, FILE_3])
        self.assertEqual(len(set(bodies)), 3)
        for body in bodies:
            self.assertIn("Date: 2026-04-11", body)

    def test_second_date_gets_its_own_folder(self):
        other = date(2026, 4, 12)
        neova_files.create_quest_notes(DAY, self.root)
        neova_files.create_quest_notes(other, self.root)
        text = (self.root / "2026-04-12" / "02-upload-note.txt").read_text(encoding="utf-8")
        self.assertIn("Date: 2026-04-12", text)
        self.assertNotIn("Date: 2026-04-11", text)

    def test_refuses_to_overwrite_and_writes_nothing_new(self):
        folder = self.root / "2026-04-11"
        folder.mkdir()
        kept = folder / "02-upload-note.txt"
        kept.write_text("keep me\n", encoding="utf-8")
        extra = folder / "extra.txt"
        extra.write_text("leave me\n", encoding="utf-8")

        with self.assertRaises(FileExistsError):
            neova_files.create_quest_notes(DAY, self.root)

        self.assertFalse((folder / "01-upload-note.txt").exists())
        self.assertFalse((folder / "03-upload-note.txt").exists())
        self.assertEqual(kept.read_text(encoding="utf-8"), "keep me\n")
        self.assertEqual(extra.read_text(encoding="utf-8"), "leave me\n")

    def test_force_rewrites_only_the_three_notes(self):
        folder = self.root / "2026-04-11"
        folder.mkdir()
        (folder / "02-upload-note.txt").write_text("old\n", encoding="utf-8")
        (folder / "extra.txt").write_text("leave me\n", encoding="utf-8")

        neova_files.create_quest_notes(DAY, self.root, force=True)

        self.assertEqual((folder / "01-upload-note.txt").read_text(encoding="utf-8"), FILE_1)
        self.assertEqual((folder / "02-upload-note.txt").read_text(encoding="utf-8"), FILE_2)
        self.assertEqual((folder / "03-upload-note.txt").read_text(encoding="utf-8"), FILE_3)
        self.assertEqual((folder / "extra.txt").read_text(encoding="utf-8"), "leave me\n")
        self.assertEqual(len(list(folder.iterdir())), 4)

    def test_second_run_keeps_bytes(self):
        paths = neova_files.create_quest_notes(DAY, self.root)
        before = [path.read_bytes() for path in paths]
        with self.assertRaises(FileExistsError) as ctx:
            neova_files.create_quest_notes(DAY, self.root)
        self.assertIn("01-upload-note.txt", str(ctx.exception))
        self.assertEqual([path.read_bytes() for path in paths], before)

    def test_rejects_non_date(self):
        with self.assertRaises(TypeError):
            neova_files.create_quest_notes("2026-04-11", self.root)  # type: ignore[arg-type]

    def test_cli_writes_notes_and_prints_paths(self):
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = neova_files.main(["--date", "2026-04-11", "--out", str(self.root)])
        self.assertEqual(code, 0)
        printed = stdout.getvalue()
        self.assertIn("Wrote 3 quest notes", printed)
        for name in ("01-upload-note.txt", "02-upload-note.txt", "03-upload-note.txt"):
            self.assertIn(name, printed)
        self.assertTrue((self.root / "2026-04-11" / "03-upload-note.txt").is_file())

    def test_cli_rejects_unpadded_date_without_creating_a_folder(self):
        stderr = StringIO()
        with redirect_stderr(stderr):
            code = neova_files.main(["--date", "20260411", "--out", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("YYYY-MM-DD", stderr.getvalue())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_cli_existing_notes_return_1(self):
        neova_files.create_quest_notes(DAY, self.root)
        stderr = StringIO()
        with redirect_stderr(stderr):
            code = neova_files.main(["--date", "2026-04-11", "--out", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("already exist", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
