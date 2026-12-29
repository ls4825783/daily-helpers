#!/usr/bin/env python3
"""Create a dated folder with three quest note text files.

The notes are local text for a daily upload quest. Nothing is uploaded.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

DEFAULT_OUT = Path("neova_quests")

NOTE_BODIES = (
    (
        "01-upload-note.txt",
        "Morning note for today's upload quest.\nThis is local file 1 of 3.\n",
    ),
    (
        "02-upload-note.txt",
        "Midday note for today's upload quest.\nThis is local file 2 of 3.\n",
    ),
    (
        "03-upload-note.txt",
        "Evening note for today's upload quest.\nThis is local file 3 of 3.\n",
    ),
)


def parse_date(value: str) -> date:
    """Return a calendar date. Only YYYY-MM-DD is accepted."""
    if not isinstance(value, str):
        raise ValueError("date must be YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("date must be YYYY-MM-DD") from None
    if parsed.isoformat() != value:
        raise ValueError("date must be YYYY-MM-DD")
    return parsed


def quest_notes(day: date) -> list[tuple[str, str]]:
    """Return the three (filename, text) notes for one date."""
    if type(day) is not date:
        raise TypeError("date must be datetime.date")
    header = f"Daily upload quest\nDate: {day.isoformat()}\n\n"
    return [(name, header + body) for name, body in NOTE_BODIES]


def create_quest_notes(day: date, root: Path, *, force: bool = False) -> list[Path]:
    """Create root/YYYY-MM-DD/ and write the three notes.

    Existing note files are left untouched unless force is set. force
    rewrites only these three names. Any other file in the folder stays.
    """
    if type(day) is not date:
        raise TypeError("date must be datetime.date")
    if not isinstance(root, Path):
        raise TypeError("out directory must be a pathlib.Path")
    notes = quest_notes(day)
    folder = root / day.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    paths = [folder / name for name, _ in notes]
    if not force:
        existing = [path for path in paths if path.exists()]
        if existing:
            listed = ", ".join(str(path) for path in existing)
            raise FileExistsError(f"quest notes already exist: {listed}")
    for path, (_, text) in zip(paths, notes, strict=True):
        path.write_text(text, encoding="utf-8", newline="\n")
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create a dated folder with 3 quest note text files for a daily upload quest."
    )
    parser.add_argument("--date", help="YYYY-MM-DD (default: today)")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="parent folder (default: neova_quests)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite this date's three note files if they already exist",
    )
    args = parser.parse_args(argv)
    try:
        day = parse_date(args.date) if args.date else date.today()
        paths = create_quest_notes(day, args.out, force=args.force)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote 3 quest notes in {paths[0].parent}")
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
