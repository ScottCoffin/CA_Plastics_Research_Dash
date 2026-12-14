"""Measure compressed Git blob growth per path group and ISO week.

Note: ``objectsize:disk`` depends on Git delta packing and packfile state,
so recent loose objects look larger until ``git gc`` repacks them.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

SCHEMA_VERSION = "git-growth-v1"
BYTES_PER_MB = 1_000_000


class GitCommandError(RuntimeError):
    """Raised when a git subprocess invocation fails."""


@dataclass(frozen=True)
class RawEntry:
    """A single non-deletion, non-submodule file change in a commit."""

    oid: str
    path: str


@dataclass(frozen=True)
class CommitRecord:
    """A commit in the target window with its raw blob changes."""

    sha: str
    committer_ts: int
    week: str
    entries: tuple[RawEntry, ...]


@dataclass(frozen=True)
class Window:
    """Date/time bounds and ISO week labels for the report window."""

    start_dt: datetime
    until_dt: datetime
    weeks: tuple[str, ...]
    full_weeks: frozenset[str]


def group_of(path: str) -> str:
    """Map a repository-relative POSIX path to its growth report group."""
    parts = path.split("/")
    if len(parts) >= 4 and parts[0] == "site" and parts[1] == "data":
        if parts[2] == "california":
            if len(parts) == 4:
                return "california/(files)"
            return f"california/{parts[3]}"
        if parts[2] == "global":
            return "global"
        return "countries"
    if len(parts) >= 3 and parts[0] == "data" and parts[1] == "processed":
        return "data/processed"
    if len(parts) >= 3 and parts[0] == "data" and parts[1] == "interim":
        return "data/interim"
    return "code and docs"


def iso_week_label(day: date) -> str:
    """Return the ISO week label (e.g. ``2026-W50``) for a calendar date."""
    iso = day.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def build_window(weeks: int, until_str: str | None, now: datetime | None = None) -> Window:
    """Compute the UTC time window, ordered ISO weeks, and completed full weeks."""
    if weeks < 1:
        raise ValueError("--weeks must be at least 1")

    if until_str is None:
        until_dt = now if now is not None else datetime.now(UTC)
        explicit_date = False
    else:
        try:
            until_date = date.fromisoformat(until_str)
        except ValueError as exc:
            raise ValueError(f"invalid --until date {until_str!r}; expected YYYY-MM-DD") from exc
        until_dt = datetime(
            until_date.year,
            until_date.month,
            until_date.day,
            23,
            59,
            59,
            999999,
            tzinfo=UTC,
        )
        explicit_date = True

    end_date = until_dt.date()
    current_monday = end_date - timedelta(days=end_date.isoweekday() - 1)
    mondays = [current_monday - timedelta(weeks=offset) for offset in range(weeks - 1, -1, -1)]

    start_monday = mondays[0]
    start_dt = datetime(
        start_monday.year, start_monday.month, start_monday.day, 0, 0, 0, tzinfo=UTC
    )

    week_labels = tuple(iso_week_label(monday) for monday in mondays)
    full_weeks: set[str] = set()
    for monday, label in zip(mondays, week_labels, strict=True):
        sunday = monday + timedelta(days=6)
        if explicit_date:
            is_over = end_date >= sunday
        else:
            next_monday = monday + timedelta(days=7)
            next_monday_dt = datetime(
                next_monday.year,
                next_monday.month,
                next_monday.day,
                0,
                0,
                0,
                tzinfo=UTC,
            )
            is_over = until_dt >= next_monday_dt
        if is_over:
            full_weeks.add(label)

    return Window(
        start_dt=start_dt,
        until_dt=until_dt,
        weeks=week_labels,
        full_weeks=frozenset(full_weeks),
    )


def run_git(repo: Path, args: list[str], stdin_text: str | None = None) -> str:
    """Run a git command in ``repo`` and return stdout, raising GitCommandError on failure."""
    cmd = ["git", "-C", str(repo), *args]
    try:
        proc = subprocess.run(
            cmd,
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            check=True,
        )
    except OSError as exc:
        raise GitCommandError(f"failed to run git: {exc}") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()
        detail = stderr if stderr else f"exit code {exc.returncode}"
        raise GitCommandError(f"git {' '.join(args[:2])} failed: {detail}") from exc
    return proc.stdout


def parse_git_log_raw(output: str, start_ts: int, until_ts: int) -> list[CommitRecord]:
    """Parse ``git log --raw --no-abbrev -z --format=%x1e%H%x1f%ct%x00`` output."""
    commits: list[CommitRecord] = []
    for chunk in output.split("\x1e"):
        if not chunk:
            continue
        parts = chunk.split("\x00")
        header = parts[0].strip()
        if not header or "\x1f" not in header:
            continue
        sha, ts_str = header.split("\x1f", 1)
        committer_ts = int(ts_str)
        if committer_ts < start_ts or committer_ts > until_ts:
            continue

        week = iso_week_label(datetime.fromtimestamp(committer_ts, tz=UTC).date())
        entries: list[RawEntry] = []
        idx = 1
        while idx < len(parts):
            meta = parts[idx].lstrip("\r\n")
            if not meta:
                idx += 1
                continue
            if meta.startswith(":"):
                fields = meta[1:].split(" ")
                if len(fields) >= 5 and idx + 1 < len(parts):
                    _old_mode, new_mode, _old_oid, new_oid, status = fields[:5]
                    path = parts[idx + 1]
                    is_deletion = status == "D" or new_oid.strip("0") == ""
                    is_submodule = new_mode == "160000"
                    if not is_deletion and not is_submodule:
                        entries.append(RawEntry(oid=new_oid, path=path))
                    idx += 2
                    continue
            idx += 1

        commits.append(
            CommitRecord(
                sha=sha,
                committer_ts=committer_ts,
                week=week,
                entries=tuple(entries),
            )
        )
    return commits


def fetch_commits(repo: Path, rev: str, window: Window) -> list[CommitRecord]:
    """Fetch non-merge commits in the window, ordered oldest-first."""
    since_iso = window.start_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    until_iso = window.until_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    output = run_git(
        repo,
        [
            "-c",
            "core.quotepath=off",
            "log",
            "--no-renames",
            "--no-merges",
            "--raw",
            "--no-abbrev",
            "--reverse",
            "-z",
            "--format=%x1e%H%x1f%ct%x00",
            f"--since={since_iso}",
            f"--until={until_iso}",
            rev,
        ],
    )
    return parse_git_log_raw(
        output,
        start_ts=int(window.start_dt.timestamp()),
        until_ts=int(window.until_dt.timestamp()),
    )


def collect_preexisting_oids(repo: Path, oldest_commit_sha: str) -> set[str]:
    """Collect object ids reachable from the parent of ``oldest_commit_sha``, if any."""
    parents_line = run_git(
        repo,
        ["rev-list", "--parents", "-n", "1", oldest_commit_sha],
    ).strip()
    tokens = parents_line.split()
    if len(tokens) <= 1:
        # Root commit has no parent, so no pre-existing objects exist before it.
        return set()

    objects_output = run_git(repo, ["rev-list", "--objects", f"{oldest_commit_sha}^"])
    preexisting: set[str] = set()
    for line in objects_output.splitlines():
        if not line:
            continue
        preexisting.add(line.split(None, 1)[0])
    return preexisting


def measure_blob_sizes(repo: Path, oids: list[str]) -> dict[str, tuple[int, int]]:
    """Return ``{oid: (objectsize, disk_size)}`` via ``git cat-file --batch-check``."""
    if not oids:
        return {}
    stdin_data = "\n".join(oids) + "\n"
    output = run_git(
        repo,
        ["cat-file", "--batch-check=%(objectname) %(objectsize) %(objectsize:disk)"],
        stdin_text=stdin_data,
    )
    sizes: dict[str, tuple[int, int]] = {}
    for line in output.splitlines():
        if not line:
            continue
        parts = line.split()
        if len(parts) != 3:
            raise GitCommandError(f"unexpected git cat-file output: {line!r}")
        oid, obj_size_str, disk_size_str = parts
        sizes[oid] = (int(obj_size_str), int(disk_size_str))
    return sizes


def aggregate_growth(
    repo: Path,
    commits: list[CommitRecord],
    window: Window,
) -> tuple[dict[str, dict[str, dict[str, int]]], int]:
    """Count each new blob once at its oldest commit in the window and aggregate by group/week."""
    if not commits:
        return {}, 0

    preexisting_oids = collect_preexisting_oids(repo, commits[0].sha)
    seen_blobs: dict[str, tuple[str, str]] = {}
    for commit in commits:
        for entry in commit.entries:
            if entry.oid in preexisting_oids or entry.oid in seen_blobs:
                continue
            seen_blobs[entry.oid] = (commit.week, entry.path)

    sizes = measure_blob_sizes(repo, list(seen_blobs.keys()))
    groups: dict[str, dict[str, dict[str, int]]] = {}
    for oid, (week, path) in seen_blobs.items():
        obj_size, disk_size = sizes[oid]
        group = group_of(path)
        if group not in groups:
            groups[group] = {w: {"files": 0, "bytes": 0, "disk_bytes": 0} for w in window.weeks}
        bucket = groups[group][week]
        bucket["files"] += 1
        bucket["bytes"] += obj_size
        bucket["disk_bytes"] += disk_size

    return groups, len(seen_blobs)


def format_report(
    groups: dict[str, dict[str, dict[str, int]]],
    window: Window,
    commit_count: int,
    blob_count: int,
) -> str:
    """Format the plain-text growth table and summary line."""
    group_totals: dict[str, int] = {
        group: sum(week_data["disk_bytes"] for week_data in weeks_map.values())
        for group, weeks_map in groups.items()
    }
    sorted_groups = sorted(groups.keys(), key=lambda g: (-group_totals[g], g))

    week_totals = {w: sum(groups[g][w]["disk_bytes"] for g in sorted_groups) for w in window.weeks}
    grand_total = sum(week_totals.values())

    headers = ["group", *window.weeks, "total (MB)"]
    rows: list[list[str]] = []
    for group in sorted_groups:
        row = [group]
        for week in window.weeks:
            row.append(f"{groups[group][week]['disk_bytes'] / BYTES_PER_MB:.1f}")
        row.append(f"{group_totals[group] / BYTES_PER_MB:.1f}")
        rows.append(row)

    all_row = ["all"]
    for week in window.weeks:
        all_row.append(f"{week_totals[week] / BYTES_PER_MB:.1f}")
    all_row.append(f"{grand_total / BYTES_PER_MB:.1f}")
    rows.append(all_row)

    col_widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            col_widths[idx] = max(col_widths[idx], len(cell))

    def render_row(cells: list[str]) -> str:
        formatted = [cells[0].ljust(col_widths[0])]
        for idx in range(1, len(cells)):
            formatted.append(cells[idx].rjust(col_widths[idx]))
        return "  ".join(formatted)

    lines = [render_row(headers)]
    for row in rows:
        lines.append(render_row(row))

    if window.full_weeks:
        full_week_bytes = sum(week_totals[w] for w in window.full_weeks)
        avg_mb = (full_week_bytes / len(window.full_weeks)) / BYTES_PER_MB
        summary = (
            f"average per full week: {avg_mb:.1f} MB; commits: {commit_count}; blobs: {blob_count}"
        )
    else:
        summary = f"no full week yet; commits: {commit_count}; blobs: {blob_count}"

    lines.append(summary)
    return "\n".join(lines)


def build_json_payload(
    groups: dict[str, dict[str, dict[str, int]]],
    window: Window,
    commit_count: int,
) -> dict[str, object]:
    """Build the ``git-growth-v1`` JSON payload."""
    group_totals = {
        group: sum(week_data["disk_bytes"] for week_data in weeks_map.values())
        for group, weeks_map in groups.items()
    }
    ordered_groups = {
        group: groups[group] for group in sorted(groups.keys(), key=lambda g: (-group_totals[g], g))
    }
    return {
        "schema": SCHEMA_VERSION,
        "weeks": list(window.weeks),
        "groups": ordered_groups,
        "commits": commit_count,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Report compressed Git blob growth by path group and ISO week.",
    )
    parser.add_argument("--weeks", type=int, default=4, help="Number of ISO weeks (default: 4)")
    parser.add_argument("--rev", default="HEAD", help="Git revision to walk (default: HEAD)")
    parser.add_argument("--repo", type=Path, default=Path("."), help="Path to Git repository")
    parser.add_argument("--json", type=Path, dest="json_path", help="Write JSON report to PATH")
    parser.add_argument("--until", help="End date YYYY-MM-DD in UTC (default: now)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    try:
        window = build_window(args.weeks, args.until)
        commits = fetch_commits(args.repo, args.rev, window)
        groups, blob_count = aggregate_growth(args.repo, commits, window)
    except (ValueError, GitCommandError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(format_report(groups, window, len(commits), blob_count))

    if args.json_path is not None:
        args.json_path.parent.mkdir(parents=True, exist_ok=True)
        payload = build_json_payload(groups, window, len(commits))
        args.json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
