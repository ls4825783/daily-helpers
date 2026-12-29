#!/usr/bin/env python3
"""Turn one day's tracker entries into a short Hinglish summary.

The message shows before→after numbers. "after" is the last snapshot on
that date. "before" is the last snapshot on an earlier date. An earlier
snapshot from the same date stays in the log but is not the before-number.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import tracker
from tracker import Entry


def build_summary(entries: list[Entry], day: date) -> str:
    """Return one Hinglish message for the snapshots on day."""
    if type(day) is not date:
        raise TypeError("day must be datetime.date")
    chosen: dict[str, tuple[int, Entry]] = {}
    prior: dict[str, tuple[int, date, Entry]] = {}
    for index, entry in enumerate(entries):
        if type(entry) is not Entry:
            raise TypeError("entries must be Entry values")
        if entry.date == day:
            current = chosen.get(entry.platform)
            if current is None or index > current[0]:
                chosen[entry.platform] = (index, entry)
        elif entry.date < day:
            current_prior = prior.get(entry.platform)
            if current_prior is None or (entry.date, index) > (current_prior[1], current_prior[0]):
                prior[entry.platform] = (index, entry.date, entry)
    if not chosen:
        return f"{day.isoformat()} ka hisaab: is date par koi entry nahi mili."

    parts: list[str] = []
    net = 0
    comparable = 0
    for platform in sorted(chosen):
        after = chosen[platform][1]
        found = prior.get(platform)
        if found is None:
            parts.append(
                f"{platform} par aaj pehli entry: points {after.points}, "
                f"streak {after.streak}, rank {after.rank}"
            )
            continue
        before = found[2]
        points_diff = after.points - before.points
        streak_diff = after.streak - before.streak
        rank_diff = after.rank - before.rank
        net += points_diff
        comparable += 1
        parts.append(
            f"{platform} par points {before.points}→{after.points} ({points_diff:+d}), "
            f"streak {before.streak}→{after.streak} ({streak_diff:+d}), "
            f"rank {before.rank}→{after.rank} ({rank_diff:+d})"
        )
    message = f"{day.isoformat()} ka hisaab: " + "; ".join(parts) + "."
    if comparable:
        message += f" Kul points badlav: {net:+d}."
    else:
        message += " Pehle koi reading nahi thi, isliye diff nahi nikla."
    return message


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print a short Hinglish summary of farming points for one date."
    )
    parser.add_argument("--date", help="YYYY-MM-DD (default: today)")
    parser.add_argument("--log", type=Path, default=tracker.DEFAULT_LOG)
    args = parser.parse_args(argv)
    try:
        day = tracker.parse_date(args.date) if args.date else date.today()
        entries = tracker.read_entries(args.log)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(build_summary(entries, day))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
