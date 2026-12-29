import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ROOT = Path(__file__).resolve().parents[1]
MODULES = ("neova_files.py", "tracker.py", "report.py")
BANNED_IMPORTS = (
    "requests",
    "urllib",
    "socket",
    "http.client",
    "httpx",
    "aiohttp",
    "ftplib",
    "smtplib",
)
BANNED_SECRET_WORDS = (
    "api_key",
    "apikey",
    "password",
    "secret",
    "credential",
    "access_token",
)


class OfflineTests(unittest.TestCase):
    def test_modules_do_not_import_network_libraries(self):
        for name in MODULES:
            text = (ROOT / name).read_text(encoding="utf-8")
            for banned in BANNED_IMPORTS:
                self.assertNotIn(f"import {banned}", text, name)
                self.assertNotIn(f"from {banned}", text, name)

    def test_modules_do_not_mention_credentials(self):
        for name in MODULES:
            lowered = (ROOT / name).read_text(encoding="utf-8").lower()
            for word in BANNED_SECRET_WORDS:
                self.assertNotIn(word, lowered, name)

    def test_tracker_appends_without_a_truncate_mode(self):
        text = (ROOT / "tracker.py").read_text(encoding="utf-8")
        self.assertIn("os.O_APPEND", text)
        self.assertNotIn("O_TRUNC", text)
        self.assertNotIn('"w"', text)
        self.assertNotIn("'w'", text)
        self.assertNotIn('"a"', text)
        self.assertNotIn("'a'", text)


if __name__ == "__main__":
    unittest.main()
