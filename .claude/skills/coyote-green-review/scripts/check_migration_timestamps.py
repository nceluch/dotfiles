#!/usr/bin/env python3
"""Flag migration and deployment-task timestamps that a generator did not produce.

`rails g migration` and the after_party generator stamp files with the current UTC
time to the second. Hand-typed stamps show up as round times, malformed names, or
dates that don't line up with when the PR was written. Hits are leads to verify.

Usage: check_migration_timestamps.py <pr-dir> [<clone> <base-ref>]
  <pr-dir> holds pr.diff and commits.txt from fetch_pr.sh.
  <clone> and <base-ref> enable the out-of-order and collision checks.
"""
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

STAMPED_DIRS = ("db/migrate/", "lib/tasks/deployment/")
STAMP = re.compile(r"^(\d+)_")
FMT = "%Y%m%d%H%M%S"


def added_files(diff_text):
    files, current = [], None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            current = line.split(" b/", 1)[1]
        elif line.startswith("new file mode") and current:
            if current.startswith(STAMPED_DIRS):
                files.append(current)
    return files


def commit_dates(pr_dir):
    path = pr_dir / "commits.txt"
    if not path.exists():
        return []
    dates = []
    for line in path.read_text().splitlines():
        parts = line.split(" ", 2)
        if len(parts) >= 2:
            try:
                dates.append(datetime.strptime(parts[1], "%Y-%m-%dT%H:%M:%SZ"))
            except ValueError:
                pass
    return dates


def base_stamps(clone, base_ref):
    stamps = {}
    for d in STAMPED_DIRS:
        out = subprocess.run(
            ["git", "-C", clone, "ls-tree", "-r", "--name-only", base_ref, d],
            capture_output=True, text=True,
        ).stdout
        for path in out.split():
            m = STAMP.match(Path(path).name)
            if m and len(m.group(1)) == 14:
                stamps.setdefault(d, {})[m.group(1)] = path
    return stamps


def check(path, first_commit, last_commit, base):
    name = Path(path).name
    m = STAMP.match(name)
    if not m:
        return ["no numeric timestamp prefix"]
    raw = m.group(1)
    if len(raw) != 14:
        return [f"timestamp {raw} is {len(raw)} digits, expected 14 (YYYYMMDDHHMMSS)"]
    try:
        ts = datetime.strptime(raw, FMT)
    except ValueError:
        return [f"timestamp {raw} is not a valid date/time"]

    issues = []
    hhmmss = raw[8:]
    if hhmmss == "000000":
        issues.append("time is exactly midnight (000000)")
    elif re.fullmatch(r"0000\d\d", hhmmss):
        issues.append(f"time {hhmmss} looks like a hand-picked sequence number")
    elif re.fullmatch(r"(\d)\1{5}", hhmmss) or hhmmss in ("123456", "012345"):
        issues.append(f"time {hhmmss} is a placeholder pattern")
    elif hhmmss.endswith("0000"):
        issues.append(f"time {hhmmss} is a round hour (minutes and seconds both 00)")
    elif hhmmss.endswith("00"):
        issues.append(f"time {hhmmss} has seconds 00 (weak lead: 1 in 60 real stamps do)")

    if first_commit and ts < first_commit - timedelta(days=30):
        issues.append(f"{(first_commit - ts).days} days before the PR's first commit ({first_commit:%Y-%m-%d})")
    if last_commit and ts > last_commit + timedelta(days=1):
        issues.append(f"after the PR's last commit ({last_commit:%Y-%m-%d}), so it is in the future relative to the work")

    dir_stamps = base.get(next(d for d in STAMPED_DIRS if path.startswith(d)), {})
    if raw in dir_stamps:
        issues.append(f"collides with {dir_stamps[raw]} on base")
    elif dir_stamps and raw < max(dir_stamps):
        issues.append(f"older than the newest base entry ({max(dir_stamps)}), so it runs out of order")
    return issues


def main():
    if len(sys.argv) not in (2, 4):
        sys.exit(__doc__)
    pr_dir = Path(sys.argv[1])
    files = added_files((pr_dir / "pr.diff").read_text())
    print("## Migration / deployment task timestamps")
    if not files:
        print("(no new migrations or deployment tasks)")
        return

    dates = commit_dates(pr_dir)
    first, last = (min(dates), max(dates)) if dates else (None, None)
    base = base_stamps(sys.argv[2], sys.argv[3]) if len(sys.argv) == 4 else {}

    seen = {}
    for path in files:
        issues = check(path, first, last, base)
        raw = STAMP.match(Path(path).name)
        if raw:
            if raw.group(1) in seen:
                issues.append(f"same timestamp as {seen[raw.group(1)]} in this PR")
            seen[raw.group(1)] = path
        print(f"{path}: " + ("; ".join(issues) if issues else "ok"))


if __name__ == "__main__":
    main()
