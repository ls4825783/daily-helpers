import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tracker


def entry(day: str, platform: str, points: int, streak: int = 0, rank: int = 1) -> tracker.Entry:
    return tracker.make_entry(date.fromisoformat(day), platform, points, streak, rank)


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.log = self.root / "data" / "points.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_append_writes_canonical_jsonl_and_keeps_old_bytes(self):
        first = entry("2026-04-10", "neova", 120, 4, 80)
        second = entry("2026-04-11", "neova", 150, 5, 74)
        tracker.append_entry(self.log, first)
        first_bytes = self.log.read_bytes()
        self.assertEqual(
            first_bytes,
            b'{"date":"2026-04-10","platform":"neova","points":120,"streak":4,"rank":80}\n',
        )
        tracker.append_entry(self.log, second)
        data = self.log.read_bytes()
        self.assertTrue(data.startswith(first_bytes))
        self.assertEqual(data.count(b"\n"), 2)
        self.assertEqual(tracker.read_entries(self.log), [first, second])

    def test_identical_snapshots_are_both_kept(self):
        snap = entry("2026-04-11", "neova", 10, 1, 2)
        tracker.append_entry(self.log, snap)
        tracker.append_entry(self.log, snap)
        self.assertEqual(tracker.read_entries(self.log), [snap, snap])

    def test_missing_trailing_newline_is_not_rewritten(self):
        raw = b'{"date":"2026-04-01","platform":"neova","points":1,"streak":0,"rank":1}'
        self.log.parent.mkdir(parents=True)
        self.log.write_bytes(raw)
        added = entry("2026-04-02", "neova", 3, 1, 4)
        tracker.append_entry(self.log, added)
        data = self.log.read_bytes()
        self.assertEqual(data[: len(raw)], raw)
        self.assertTrue(data.startswith(raw + b"\n"))
        self.assertEqual(tracker.read_entries(self.log)[0].points, 1)
        self.assertEqual(tracker.read_entries(self.log)[1], added)

    def test_read_does_not_change_bytes(self):
        tracker.append_entry(self.log, entry("2026-04-11", "neova", 1, 0, 1))
        before = self.log.read_bytes()
        tracker.read_entries(self.log)
        self.assertEqual(self.log.read_bytes(), before)

    def test_invalid_snapshot_does_not_create_a_log(self):
        with self.assertRaises(ValueError):
            tracker.make_entry(date(2026, 4, 11), "neova", -1, 0, 1)
        with self.assertRaises(ValueError):
            tracker.make_entry(date(2026, 4, 11), "neova", 1, -1, 1)
        with self.assertRaises(ValueError):
            tracker.make_entry(date(2026, 4, 11), "neova", 1, 0, 0)
        with self.assertRaises(ValueError):
            tracker.make_entry(date(2026, 4, 11), "neova", True, 0, 1)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            tracker.make_entry(date(2026, 4, 11), "   ", 1, 0, 1)
        with self.assertRaises(ValueError):
            tracker.make_entry(date(2026, 4, 11), "neo\nva", 1, 0, 1)
        with self.assertRaises(ValueError):
            tracker.make_entry(date(2026, 4, 11), "a\u2028b", 1, 0, 1)
        self.assertFalse(self.log.exists())

    def test_line_separator_in_a_hand_built_entry_is_not_appended(self):
        bad = tracker.Entry(date(2026, 4, 11), "a\u2028b", 1, 0, 1)
        with self.assertRaises(ValueError):
            tracker.append_entry(self.log, bad)
        self.assertFalse(self.log.exists())

    def test_platform_is_stripped_and_length_limited(self):
        made = tracker.make_entry(date(2026, 4, 11), "  neova  ", 1, 0, 1)
        self.assertEqual(made.platform, "neova")
        tracker.make_entry(date(2026, 4, 11), "n" * 64, 0, 0, 1)
        with self.assertRaises(ValueError):
            tracker.make_entry(date(2026, 4, 11), "n" * 65, 0, 0, 1)

    def test_unicode_platform_roundtrip(self):
        made = entry("2026-04-11", "नीओवा", 8, 2, 3)
        tracker.append_entry(self.log, made)
        self.assertIn("नीओवा".encode("utf-8"), self.log.read_bytes())
        self.assertEqual(tracker.read_entries(self.log), [made])

    def test_bad_lines_name_the_line_and_do_not_change_the_file(self):
        self.log.parent.mkdir(parents=True)
        text = "\n".join(
            [
                '{"date":"2026-04-01","platform":"neova","points":1,"streak":0,"rank":1}',
                "not-json",
                "",
            ]
        )
        self.log.write_text(text, encoding="utf-8")
        before = self.log.read_bytes()
        with self.assertRaises(tracker.LogFormatError) as ctx:
            tracker.read_entries(self.log)
        self.assertIn(f"{self.log}:2:", str(ctx.exception))
        self.assertIn("invalid JSON", str(ctx.exception))
        self.assertEqual(self.log.read_bytes(), before)

    def test_schema_errors(self):
        cases = [
            ('{"platform":"neova","points":1,"streak":0,"rank":1}', "missing date"),
            ('{"date":"20260411","platform":"neova","points":1,"streak":0,"rank":1}', "YYYY-MM-DD"),
            ('{"date":"2026-04-01","platform":"neova","points":true,"streak":0,"rank":1}', "points must be an integer"),
            ('{"date":"2026-04-01","platform":" neova","points":1,"streak":0,"rank":1}', "whitespace"),
            ('{"date":"2026-04-01","platform":"neova","points":1,"streak":0}', "missing rank"),
            ("[]", "JSON object"),
        ]
        for raw, snippet in cases:
            with self.subTest(raw=raw):
                data = json.loads(raw)
                with self.assertRaises(tracker.LogFormatError) as ctx:
                    tracker.entry_from_dict(data, location="log:1")
                self.assertIn(snippet, str(ctx.exception))

    def test_unknown_keys_are_ignored(self):
        data = {
            "date": "2026-04-01",
            "platform": "neova",
            "points": 1,
            "streak": 0,
            "rank": 1,
            "note": "hi",
        }
        made = tracker.entry_from_dict(data, location="log:1")
        self.assertEqual(made, entry("2026-04-01", "neova", 1, 0, 1))

    def test_diff_window_is_inclusive_and_per_platform(self):
        entries = [
            entry("2026-04-11", "neova", 50, 4, 8),
            entry("2026-04-04", "neova", 10, 1, 12),
            entry("2026-04-05", "neova", 20, 1, 10),
            entry("2026-04-12", "neova", 99, 9, 1),
            entry("2026-04-11", "grass", 5, 1, 3),
            entry("2026-04-01", "old", 7, 1, 9),
        ]
        report = tracker.diff_last_days(entries, end=date(2026, 4, 11), days=7)
        self.assertEqual(report.start, date(2026, 4, 5))
        self.assertEqual(report.end, date(2026, 4, 11))
        self.assertEqual([item.platform for item in report.platforms], ["grass", "neova"])
        grass, neova = report.platforms
        self.assertIsNone(grass.points_diff)
        self.assertEqual(grass.count, 1)
        self.assertEqual(neova.first.points, 20)
        self.assertEqual(neova.last.points, 50)
        self.assertEqual(neova.points_diff, 30)
        self.assertEqual(neova.streak_diff, 3)
        self.assertEqual(neova.rank_diff, -2)
        self.assertEqual(neova.count, 2)
        self.assertEqual(
            tracker.format_diff(report),
            "\n".join(
                [
                    "Window: 2026-04-05 to 2026-04-11 (7 days).",
                    "grass: only one entry in window (2026-04-11): points 5, streak 1, rank 3. No diff.",
                    "neova: points 20→50 (+30), streak 1→4 (+3), rank 10→8 (-2). "
                    "2 entries, 2026-04-05 to 2026-04-11.",
                ]
            ),
        )

    def test_same_day_diff_uses_file_order(self):
        entries = [
            entry("2026-04-11", "neova", 50, 2, 5),
            entry("2026-04-11", "neova", 40, 2, 6),
        ]
        report = tracker.diff_last_days(entries, end=date(2026, 4, 11), days=1)
        item = report.platforms[0]
        self.assertEqual(item.count, 2)
        self.assertEqual(item.points_diff, -10)
        text = tracker.format_diff(report)
        self.assertIn("Window: 2026-04-11 to 2026-04-11 (1 day).", text)
        self.assertIn("points 50→40 (-10)", text)

    def test_empty_window(self):
        report = tracker.diff_last_days([], end=date(2026, 4, 11), days=7)
        self.assertEqual(
            tracker.format_diff(report),
            "Window: 2026-04-05 to 2026-04-11 (7 days).\nNo entries in this window.",
        )

    def test_platforms_are_case_sensitive(self):
        entries = [
            entry("2026-04-11", "neova", 1, 0, 1),
            entry("2026-04-11", "Neova", 2, 0, 1),
        ]
        report = tracker.diff_last_days(entries, end=date(2026, 4, 11), days=7)
        self.assertEqual([item.platform for item in report.platforms], ["Neova", "neova"])

    def test_days_must_be_positive(self):
        with self.assertRaises(ValueError):
            tracker.diff_last_days([], end=date(2026, 4, 11), days=0)
        with self.assertRaises(ValueError):
            tracker.diff_last_days([], end=date(2026, 4, 11), days=True)  # type: ignore[arg-type]

    def test_cli_add_diff_and_failed_add(self):
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = tracker.main(
                [
                    "add",
                    "--date",
                    "2026-04-11",
                    "--platform",
                    " neova ",
                    "--points",
                    "150",
                    "--streak",
                    "5",
                    "--rank",
                    "42",
                    "--log",
                    str(self.log),
                ]
            )
        self.assertEqual(code, 0)
        self.assertIn("Appended neova 2026-04-11", stdout.getvalue())
        self.assertIn('"platform":"neova"', self.log.read_text(encoding="utf-8"))

        stderr = StringIO()
        before = self.log.read_bytes()
        with redirect_stderr(stderr):
            code = tracker.main(
                [
                    "add",
                    "--date",
                    "20260411",
                    "--platform",
                    "neova",
                    "--points",
                    "-3",
                    "--streak",
                    "0",
                    "--rank",
                    "1",
                    "--log",
                    str(self.log),
                ]
            )
        self.assertEqual(code, 1)
        self.assertIn("YYYY-MM-DD", stderr.getvalue())
        self.assertEqual(self.log.read_bytes(), before)

        missing = self.root / "missing.jsonl"
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = tracker.main(["diff", "--date", "2026-04-11", "--log", str(missing)])
        self.assertEqual(code, 0)
        self.assertFalse(missing.exists())
        self.assertIn("No entries in this window.", stdout.getvalue())

    def test_cli_rejects_non_integer_points_without_creating_parent(self):
        stderr = StringIO()
        with redirect_stderr(stderr):
            code = tracker.main(
                [
                    "add",
                    "--date",
                    "2026-04-11",
                    "--platform",
                    "neova",
                    "--points",
                    "1.5",
                    "--streak",
                    "0",
                    "--rank",
                    "1",
                    "--log",
                    str(self.log),
                ]
            )
        self.assertEqual(code, 1)
        self.assertIn("points must be an integer", stderr.getvalue())
        self.assertFalse(self.log.exists())
        self.assertFalse(self.log.parent.exists())

    def test_cli_requires_add_fields(self):
        with redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                tracker.main(["add"])
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
