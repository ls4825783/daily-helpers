import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import report
import tracker


def entry(day: str, platform: str, points: int, streak: int, rank: int) -> tracker.Entry:
    return tracker.make_entry(date.fromisoformat(day), platform, points, streak, rank)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "points.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_summary_uses_previous_date_and_last_snapshot_today(self):
        entries = [
            entry("2026-04-01", "neova", 1, 0, 90),
            entry("2026-04-09", "neova", 15, 2, 40),
            entry("2026-04-11", "neova", 18, 9, 99),
            entry("2026-04-11", "neova", 21, 3, 38),
            entry("2026-04-11", "grass", 5, 1, 100),
            entry("2026-04-12", "neova", 1000, 4, 1),
        ]
        self.assertEqual(
            report.build_summary(entries, date(2026, 4, 11)),
            "2026-04-11 ka hisaab: grass par aaj pehli entry: points 5, streak 1, rank 100; "
            "neova par points 15→21 (+6), streak 2→3 (+1), rank 40→38 (-2). "
            "Kul points badlav: +6.",
        )
        later = report.build_summary(entries, date(2026, 4, 12))
        self.assertIn("points 21→1000 (+979)", later)
        self.assertNotIn("18→", later)

    def test_first_entry_and_empty_day(self):
        entries = [entry("2026-04-11", "neova", 150, 5, 42)]
        self.assertEqual(
            report.build_summary(entries, date(2026, 4, 11)),
            "2026-04-11 ka hisaab: neova par aaj pehli entry: points 150, streak 5, rank 42. "
            "Pehle koi reading nahi thi, isliye diff nahi nikla.",
        )
        self.assertEqual(
            report.build_summary(entries, date(2026, 4, 12)),
            "2026-04-12 ka hisaab: is date par koi entry nahi mili.",
        )

    def test_net_includes_gains_and_drops(self):
        entries = [
            entry("2026-04-10", "alpha", 10, 1, 2),
            entry("2026-04-10", "beta", 20, 1, 2),
            entry("2026-04-11", "alpha", 15, 1, 2),
            entry("2026-04-11", "beta", 15, 1, 2),
        ]
        self.assertEqual(
            report.build_summary(entries, date(2026, 4, 11)),
            "2026-04-11 ka hisaab: alpha par points 10→15 (+5), streak 1→1 (+0), rank 2→2 (+0); "
            "beta par points 20→15 (-5), streak 1→1 (+0), rank 2→2 (+0). "
            "Kul points badlav: +0.",
        )

    def test_cli_prints_summary_without_rewriting_the_log(self):
        tracker.append_entry(self.log, entry("2026-04-10", "neova", 120, 4, 80))
        tracker.append_entry(self.log, entry("2026-04-11", "neova", 150, 5, 74))
        before = self.log.read_bytes()
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = report.main(["--date", "2026-04-11", "--log", str(self.log)])
        self.assertEqual(code, 0)
        self.assertEqual(
            stdout.getvalue().rstrip("\n"),
            "2026-04-11 ka hisaab: neova par points 120→150 (+30), "
            "streak 4→5 (+1), rank 80→74 (-6). Kul points badlav: +30.",
        )
        diff_out = StringIO()
        with redirect_stdout(diff_out):
            diff_code = tracker.main(["diff", "--date", "2026-04-11", "--days", "7", "--log", str(self.log)])
        self.assertEqual(diff_code, 0)
        self.assertIn("points 120→150 (+30)", diff_out.getvalue())
        self.assertEqual(self.log.read_bytes(), before)

    def test_cli_bad_log_returns_1(self):
        self.log.write_text("nope\n", encoding="utf-8")
        stderr = StringIO()
        with redirect_stderr(stderr):
            code = report.main(["--date", "2026-04-11", "--log", str(self.log)])
        self.assertEqual(code, 1)
        self.assertIn("invalid JSON", stderr.getvalue())
        self.assertEqual(self.log.read_text(encoding="utf-8"), "nope\n")


if __name__ == "__main__":
    unittest.main()
