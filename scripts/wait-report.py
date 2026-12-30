#!/usr/bin/env python3
"""Show how long work waited for the owner, and how long the agent worked, from session transcripts.

Reads the main transcripts (*.jsonl) of each project folder, not those of subagents.
A row counts once, also when a resumed session copied it.

- work: from a message of the owner to the last answer of the agent, without the dialogs
- wait: from the last answer to the next message of the owner. For a dialog, the time it was open
- step: what the last answer asked for. It comes from a text search, so it is an estimate

A wait or work time of 4 hours or more is left out, and counted in the last line. A queued
message has no wait. Sessions that ran side by side count twice. A wait also holds the time in
which the owner read, tested or did other work.

Usage:
    wait-report.py [folder ...] [--by step|repo|week] [--days N] [--until YYYY-MM-DD] [--json]

folder   a projects folder (default ~/.claude/projects). Give several to add them up
--by     one line for each step (default), repo or week (the date of its Monday)
--days   length of the window in days (default 14). Days are UTC
--until  last day of the window (default today)

Python 3.8, no third-party dependencies.
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

LIMIT = 4 * 3600
DIALOGS = {"AskUserQuestion": "Question dialog", "ExitPlanMode": "Plan dialog"}
NOTHING = "Nothing asked"
# The first match wins. Only the end of the answer is searched.
STEPS = [
    ("Merge a PR and clean up", r"gh pr (ready|merge)|merge (it|the pr|#?\d)|gh poi"),
    (
        "Allow a commit or a push",
        r"\b(commit|push)\b[^.\n]{0,80}\?|ok to commit|may i commit|git push",
    ),
    (
        "Approve a spec or a plan",
        r"approve|approval|go ahead|shall i (start|build)|start coding|spec\b[^\n]*\?",
    ),
    ("Run a command", r"/clear|run (this|these|the)|second terminal|```(sh|bash)"),
    ("Question in the text", r"\?\s*$|needs input"),
]
SEARCHED = 1500


def main(argv):
    args = parse_args(argv)
    missing = [folder for folder in args.folders if not Path(folder).is_dir()]
    if missing:
        print("wait-report: no such folder: %s" % ", ".join(missing), file=sys.stderr)
        return 2
    since = args.until - datetime.timedelta(days=args.days - 1)
    waits = Waits(since.isoformat(), args.until.isoformat())
    for folder in args.folders:
        for path in sorted(Path(folder).glob("*/*.jsonl")):
            waits.read_file(path)
    report = waits.report(args.by)
    print(json.dumps(report, indent=1) if args.json else as_text(report))
    return 0


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folders", nargs="*", default=[str(Path.home() / ".claude" / "projects")])
    parser.add_argument("--by", choices=("step", "repo", "week"), default="step")
    parser.add_argument("--days", type=int, default=14)
    today = datetime.datetime.now(datetime.timezone.utc).date()
    parser.add_argument("--until", type=datetime.date.fromisoformat, default=today)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


class Waits:
    """The waits and the work of a window of days."""

    def __init__(self, since, until):
        self.since, self.until = since, until
        self.seen = set()
        self.items = []  # {step, repo, week, wait, work} in seconds. None: not known or left out
        self.left_out = 0

    def read_file(self, path):
        session = Session(self)
        with path.open(errors="replace") as lines:
            for line in lines:
                # The text test is much faster than JSON on every line.
                if '"user"' not in line and '"assistant"' not in line:
                    continue
                try:
                    row = json.loads(line)
                    kind, content, at = row["type"], row["message"]["content"], seconds(row["timestamp"])
                except (ValueError, KeyError, TypeError):
                    continue
                if row.get("uuid") in self.seen or row.get("isSidechain"):
                    continue
                self.seen.add(row.get("uuid"))
                if kind == "assistant":
                    session.answer(content, at)
                elif kind == "user":
                    session.user(row, content, at)

    def add(self, step, row, wait, work):
        day = row["timestamp"][:10]
        if not self.since <= day <= self.until:
            return
        date = datetime.date.fromisoformat(day)
        self.items.append(
            {
                "step": step,
                "repo": repo_of(row.get("cwd") or "unknown"),
                "week": (date - datetime.timedelta(days=date.weekday())).isoformat(),
                "wait": self.limited(wait),
                "work": self.limited(work),
            }
        )

    def limited(self, value):
        if value is not None and value >= LIMIT:
            self.left_out += 1
            return None
        return value

    def report(self, by):
        groups = {}
        for item in self.items:
            group = groups.setdefault(item[by], {by: item[by], "waits": 0, "wait": 0, "work": 0})
            group["waits"] += item["wait"] is not None
            group["wait"] += item["wait"] or 0
            group["work"] += item["work"] or 0
        rows = [group for group in groups.values() if group["waits"] or group["work"]]
        rows.sort(key=(lambda row: row["week"]) if by == "week" else (lambda row: -row["wait"] - row["work"]))
        total = {by: "Sum"}
        for key in ("waits", "wait", "work"):
            total[key] = sum(row[key] for row in rows)
        return {
            "since": self.since,
            "until": self.until,
            "by": by,
            "rows": rows,
            "sum": total,
            "left_out": self.left_out,
        }


class Session:
    """Follows one transcript from message to message."""

    def __init__(self, waits):
        self.waits = waits
        self.started = None  # time of the last message of the owner
        self.answered = None  # time of the last row of the agent
        self.text = ""
        self.dialogs = {}  # open dialogs: call id: (name, time)
        self.in_dialogs = 0

    def answer(self, content, at):
        self.answered = at
        for block in blocks(content):
            if block.get("type") == "text":
                self.text = block.get("text", "")
            elif block.get("type") == "tool_use" and block.get("name") in DIALOGS:
                self.dialogs[block["id"]] = (block["name"], at)

    def user(self, row, content, at):
        for block in blocks(content):
            if block.get("type") == "tool_result" and block.get("tool_use_id") in self.dialogs:
                name, opened = self.dialogs.pop(block["tool_use_id"])
                self.in_dialogs += at - opened
                self.waits.add(DIALOGS[name], row, at - opened, None)
        if is_owner(row):
            self.next_message(row, at)

    def next_message(self, row, at):
        if self.answered is not None:
            work = None
            if self.started is not None:
                work = max(0, self.answered - self.started - self.in_dialogs)
            queued = row.get("promptSource") == "queued" or at < self.answered
            self.waits.add(step_of(self.text), row, None if queued else at - self.answered, work)
        self.started, self.answered, self.text, self.in_dialogs = at, None, "", 0
        self.dialogs.clear()


def blocks(content):
    return [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []


def is_owner(row):
    origin = row.get("origin")
    return (origin.get("kind") if isinstance(origin, dict) else origin) == "human"


def step_of(text):
    end = text[-SEARCHED:]
    return next((name for name, pattern in STEPS if re.search(pattern, end, re.I)), NOTHING)


def repo_of(cwd):
    """The folder name of the repo, also for a worktree in it."""
    return re.split(r"[/\\]\.claude[/\\]worktrees", cwd)[0].replace("\\", "/").rstrip("/").split("/")[-1]


def seconds(timestamp):
    return datetime.datetime.fromisoformat(timestamp.replace("Z", "+00:00")).timestamp()


def as_text(report):
    by = report["by"]
    lines = ["%s to %s (UTC)" % (report["since"], report["until"])]
    lines.append("%-26s %6s %8s %8s %8s %11s" % (by, "waits", "wait", "work", "total", "wait share"))
    for row in report["rows"] + [report["sum"]]:
        total = row["wait"] + row["work"]
        share = "%.0f%%" % (100 * row["wait"] / total) if total else "-"
        hours = ["%.1f h" % (value / 3600) for value in (row["wait"], row["work"], total)]
        lines.append("%-26s %6d %8s %8s %8s %11s" % (row[by], row["waits"], *hours, share))
    lines.append("left out, 4 hours or more: %d" % report["left_out"])
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
