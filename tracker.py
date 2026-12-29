#!/usr/bin/env python3
"""Append-only JSONL log of daily farming points.

Each line is one snapshot: date, platform, points, streak, rank.
Adding a snapshot only appends. Earlier lines are never rewritten,
and there is no edit or delete command.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

DEFAULT_LOG = Path("data") / "points.jsonl"
PLATFORM_MAX_LENGTH = 64
DEFAULT_WINDOW_DAYS = 7
# json.dumps does not escape these, and str.splitlines() treats them as breaks.
_LINE_BREAKS = frozenset("\x85\u2028\u2029")


class LogFormatError(ValueError):
    """The log file has a line this tool cannot read."""


@dataclass(frozen=True)
class Entry:
    date: date
    platform: str
    points: int
    streak: int
    rank: int


@dataclass(frozen=True)
class PlatformDiff:
    """Earliest and latest snapshots for one platform inside a window."""

    platform: str
    first: Entry
    last: Entry
    count: int

    def _span(self, start: int, end: int) -> int | None:
        if self.count < 2:
            return None
        return end - start

    @property
    def points_diff(self) -> int | None:
        return self._span(self.first.points, self.last.points)

    @property
    def streak_diff(self) -> int | None:
        return self._span(self.first.streak, self.last.streak)

    @property
    def rank_diff(self) -> int | None:
        return self._span(self.first.rank, self.last.rank)


@dataclass(frozen=True)
class DiffReport:
    start: date
    end: date
    days: int
    platforms: tuple[PlatformDiff, ...]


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


def make_entry(day: date, platform: str, points: int, streak: int, rank: int) -> Entry:
    """Validate a snapshot. points and streak are >= 0, rank is >= 1."""
    if type(day) is not date:
        raise TypeError("date must be datetime.date")
    return Entry(
        date=day,
        platform=_clean_platform(platform, strip=True),
        points=_clean_count("points", points, minimum=0),
        streak=_clean_count("streak", streak, minimum=0),
        rank=_clean_count("rank", rank, minimum=1),
    )


def _clean_platform(platform: object, *, strip: bool) -> str:
    if type(platform) is not str:
        raise ValueError("platform must be a string")
    if strip:
        platform = platform.strip()
    elif platform != platform.strip():
        raise ValueError("platform cannot start or end with whitespace")
    if not platform:
        raise ValueError("platform is required")
    if any(ord(ch) < 32 or ch in _LINE_BREAKS for ch in platform):
        raise ValueError("platform cannot contain control characters")
    if len(platform) > PLATFORM_MAX_LENGTH:
        raise ValueError(f"platform must be {PLATFORM_MAX_LENGTH} characters or fewer")
    return platform


def _clean_count(label: str, value: object, *, minimum: int) -> int:
    # Reject bools. bool is a subclass of int, so isinstance would let them through.
    if type(value) is not int:
        raise ValueError(f"{label} must be an integer")
    if value < minimum:
        raise ValueError(f"{label} must be >= {minimum}")
    return value


def _require_date(data: dict, location: str) -> date:
    if "date" not in data:
        raise LogFormatError(f"{location}: missing date")
    raw = data["date"]
    if type(raw) is not str:
        raise LogFormatError(f"{location}: date must be YYYY-MM-DD")
    try:
        return parse_date(raw)
    except ValueError:
        raise LogFormatError(f"{location}: date must be YYYY-MM-DD") from None


def entry_from_dict(data: object, *, location: str) -> Entry:
    """Build an Entry from one JSON object. Unknown keys are ignored."""
    if type(data) is not dict:
        raise LogFormatError(f"{location}: each line must be a JSON object")
    day = _require_date(data, location)
    try:
        platform = _clean_platform(data["platform"], strip=False)
        points = _clean_count("points", data["points"], minimum=0)
        streak = _clean_count("streak", data["streak"], minimum=0)
        rank = _clean_count("rank", data["rank"], minimum=1)
    except KeyError as exc:
        raise LogFormatError(f"{location}: missing {exc.args[0]}") from None
    except ValueError as exc:
        raise LogFormatError(f"{location}: {exc}") from None
    return Entry(date=day, platform=platform, points=points, streak=streak, rank=rank)


def read_entries(path: Path) -> list[Entry]:
    """Read every snapshot. A missing file is an empty log, not an error.

    Reading does not create or modify the file.
    """
    if not isinstance(path, Path):
        raise TypeError("log path must be a pathlib.Path")
    if not path.exists():
        return []
    if path.is_dir():
        raise LogFormatError(f"{path}: log path is a directory")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise LogFormatError(f"{path}: log is not valid UTF-8") from exc
    entries: list[Entry] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            raise LogFormatError(f"{path}:{lineno}: invalid JSON") from None
        entries.append(entry_from_dict(data, location=f"{path}:{lineno}"))
    return entries


def append_entry(path: Path, entry: Entry) -> None:
    """Append one snapshot. Existing bytes are not rewritten."""
    if not isinstance(path, Path):
        raise TypeError("log path must be a pathlib.Path")
    if type(entry) is not Entry:
        raise TypeError("entry must be an Entry")
    _append_line(path, _serialize(entry))


def _serialize(entry: Entry) -> str:
    payload = {
        "date": entry.date.isoformat(),
        "platform": entry.platform,
        "points": entry.points,
        "streak": entry.streak,
        "rank": entry.rank,
    }
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if line.splitlines() != [line]:
        raise ValueError("log record must be a single line")
    return line


def _needs_leading_newline(path: Path) -> bool:
    """True when a non-empty file does not already end in a newline.

    The missing newline is written as part of the appended bytes so the
    previous line is not rewritten.
    """
    if not path.exists():
        return False
    size = path.stat().st_size
    if size == 0:
        return False
    with path.open("rb") as handle:
        handle.seek(size - 1)
        return handle.read(1) != b"\n"


def _append_line(path: Path, line: str) -> None:
    blob = line.encode("utf-8")
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    prefix = b"\n" if _needs_leading_newline(path) else b""
    payload = prefix + blob + b"\n"
    # O_APPEND only adds bytes at the end. It cannot truncate the file.
    fd = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o644)
    try:
        view = memoryview(payload)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError(f"failed to append to {path}")
            view = view[written:]
    finally:
        os.close(fd)


def diff_last_days(
    entries: list[Entry],
    *,
    end: date,
    days: int = DEFAULT_WINDOW_DAYS,
) -> DiffReport:
    """Diff each platform across an inclusive calendar window.

    The baseline is the earliest snapshot inside the window, not the day
    before it. One snapshot has no diff. Platforms with no snapshot in
    the window are omitted.
    """
    if type(end) is not date:
        raise TypeError("end must be datetime.date")
    if type(days) is not int or days < 1:
        raise ValueError("days must be a positive integer")
    start = end - timedelta(days=days - 1)
    grouped: dict[str, list[tuple[int, Entry]]] = {}
    for index, entry in enumerate(entries):
        if type(entry) is not Entry:
            raise TypeError("entries must be Entry values")
        if start <= entry.date <= end:
            grouped.setdefault(entry.platform, []).append((index, entry))
    platforms: list[PlatformDiff] = []
    for platform in sorted(grouped):
        group = grouped[platform]
        _, first = min(group, key=lambda pair: (pair[1].date, pair[0]))
        _, last = max(group, key=lambda pair: (pair[1].date, pair[0]))
        platforms.append(
            PlatformDiff(platform=platform, first=first, last=last, count=len(group))
        )
    return DiffReport(start=start, end=end, days=days, platforms=tuple(platforms))


def format_diff(report: DiffReport) -> str:
    """Plain-text view of a DiffReport."""
    unit = "day" if report.days == 1 else "days"
    lines = [
        f"Window: {report.start.isoformat()} to {report.end.isoformat()} ({report.days} {unit})."
    ]
    if not report.platforms:
        lines.append("No entries in this window.")
        return "\n".join(lines)
    for item in report.platforms:
        lines.append(_format_platform_diff(item))
    return "\n".join(lines)


def _format_platform_diff(item: PlatformDiff) -> str:
    points_diff = item.points_diff
    streak_diff = item.streak_diff
    rank_diff = item.rank_diff
    if points_diff is None or streak_diff is None or rank_diff is None:
        entry = item.last
        return (
            f"{item.platform}: only one entry in window ({entry.date.isoformat()}): "
            f"points {entry.points}, streak {entry.streak}, rank {entry.rank}. No diff."
        )
    return (
        f"{item.platform}: points {item.first.points}→{item.last.points} ({points_diff:+d}), "
        f"streak {item.first.streak}→{item.last.streak} ({streak_diff:+d}), "
        f"rank {item.first.rank}→{item.last.rank} ({rank_diff:+d}). "
        f"{item.count} entries, {item.first.date.isoformat()} to {item.last.date.isoformat()}."
    )


def _parse_cli_int(label: str, raw: str) -> int:
    if type(raw) is not str or re.fullmatch(r"-?\d+", raw) is None:
        raise ValueError(f"{label} must be an integer")
    return int(raw)


def _parse_positive_days(raw: str) -> int:
    if type(raw) is not str or re.fullmatch(r"\d+", raw) is None:
        raise ValueError("days must be a positive integer")
    value = int(raw)
    if value < 1:
        raise ValueError("days must be a positive integer")
    return value


def _cmd_add(args: argparse.Namespace) -> int:
    entry = make_entry(
        parse_date(args.date),
        args.platform,
        _parse_cli_int("points", args.points),
        _parse_cli_int("streak", args.streak),
        _parse_cli_int("rank", args.rank),
    )
    append_entry(args.log, entry)
    print(
        f"Appended {entry.platform} {entry.date.isoformat()}: "
        f"points {entry.points}, streak {entry.streak}, rank {entry.rank} -> {args.log}"
    )
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    end = parse_date(args.date) if args.date else date.today()
    days = _parse_positive_days(args.days)
    report = diff_last_days(read_entries(args.log), end=end, days=days)
    print(format_diff(report))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Append-only log of daily farming points.")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="append one points snapshot")
    add.add_argument("--date", required=True, help="YYYY-MM-DD")
    add.add_argument("--platform", required=True)
    add.add_argument("--points", required=True, help="current total, integer >= 0")
    add.add_argument("--streak", required=True, help="current streak, integer >= 0")
    add.add_argument("--rank", required=True, help="current rank, integer >= 1")
    add.add_argument("--log", type=Path, default=DEFAULT_LOG)

    diff = sub.add_parser("diff", help="show each platform's change over the last N days")
    diff.add_argument("--date", help="last day of the window, YYYY-MM-DD (default: today)")
    diff.add_argument(
        "--days",
        default=str(DEFAULT_WINDOW_DAYS),
        help="window length in days, including the end date (default: 7)",
    )
    diff.add_argument("--log", type=Path, default=DEFAULT_LOG)

    args = parser.parse_args(argv)
    try:
        if args.command == "add":
            return _cmd_add(args)
        if args.command == "diff":
            return _cmd_diff(args)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"error: unknown command {args.command}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
