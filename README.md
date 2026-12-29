# Daily quest notes and farming points

Three local Python scripts. They create text files and an append-only points log. They do not upload anything, open a network connection, or store credentials.

Points, streak, and rank are snapshots (the numbers that day), not deltas. The scripts calculate the change.

Dates are calendar dates, `YYYY-MM-DD`. "Today" is the machine's local date. Paths are relative to the current working directory. One writer at a time; the log is not locked.

Python 3.11, standard library only.

## Quest notes

`neova_files.py` creates `neova_quests/YYYY-MM-DD/` with three text notes:

- `01-upload-note.txt`
- `02-upload-note.txt`
- `03-upload-note.txt`

Edit the wording before you upload the files yourself. Running the same date again fails if any of the three notes already exist. `--force` rewrites those three names and leaves every other file in the folder alone.

```bash
python neova_files.py --date 2026-04-11
python neova_files.py --date 2026-04-11 --force
python neova_files.py --out /tmp/quests
```

## Points log

`tracker.py` appends snapshots to `data/points.jsonl`. Each line is one JSON object:

```json
{"date":"2026-04-11","platform":"neova","points":150,"streak":5,"rank":42}
```

| Field | Rule |
| --- | --- |
| date | `YYYY-MM-DD` |
| platform | name, 1 to 64 characters. `add` strips surrounding whitespace. Line breaks are rejected |
| points | current total, integer >= 0 |
| streak | current streak, integer >= 0 |
| rank | current rank, integer >= 1 (1 is the top) |

There is no edit or delete command. A bad snapshot is refused before the file is touched. To correct a mistake, append a new snapshot; the old line stays. `diff` and `report.py` only read the file. A missing log is treated as empty and is not created by a read.

`diff` uses an inclusive calendar window that ends on `--date` (default today) and is `--days` long (default 7). For each platform it compares the earliest snapshot inside the window with the latest. One snapshot is not a diff. Snapshots outside the window are ignored. `Neova` and `neova` are different platforms.

```bash
python tracker.py add --date 2026-04-10 --platform neova --points 120 --streak 4 --rank 80
python tracker.py add --date 2026-04-11 --platform neova --points 150 --streak 5 --rank 74
python tracker.py diff --date 2026-04-11 --days 7
```

```text
Window: 2026-04-05 to 2026-04-11 (7 days).
neova: points 120→150 (+30), streak 4→5 (+1), rank 80→74 (-6). 2 entries, 2026-04-10 to 2026-04-11.
```

## Hinglish summary

`report.py` prints one short message for a date. For each platform logged that day, the message shows the previous snapshot's numbers going to that day's latest numbers (`before→after`). The previous snapshot is the latest entry strictly before that date. If a platform was logged more than once that day, the last line is the "after" number. The total at the end adds only platforms that already had an earlier snapshot.

```bash
python report.py --date 2026-04-11
```

```text
2026-04-11 ka hisaab: neova par points 120→150 (+30), streak 4→5 (+1), rank 80→74 (-6). Kul points badlav: +30.
```

A platform with no earlier snapshot is called out as a first entry, and a date with no lines says no entry was found.

## Tests

```bash
python -m unittest discover -s tests -t .
```
