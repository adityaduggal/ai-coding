#!/usr/bin/env python3
"""Count the tokens that Bash read, search and list calls cost, from session transcripts.

Reads every *.jsonl transcript under a projects dir (default ~/.claude/projects).
For each Bash call it takes the result text and classifies the command with
the rule of deny-bash-reads.py:

- read: every segment is cat, head, tail, sed -n, grep, rg, ls or find
  (Read, Grep and Glob could have made the call)
- other: any other Bash call (mixed chains count here)

It also reports the Read tool results, and the reply text (assistant text
blocks) of each session, so a caveman and a non-caveman session compare.
Tokens are characters / 4. Bash figures are partly after the RTK filter, so the
read total is an upper bound on the saving.

Usage:
    bash-read-audit.py [projects dir] [--since YYYY-MM-DD] [--sessions N] [--json]

--since DATE  only records from that UTC date on, to compare before and after a change

--sessions N  show the N sessions with the largest replies (default 10)
--json        print the numbers as JSON, for the token-budget history table

Python 3.8, no third-party dependencies.
"""

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_denier():
    spec = importlib.util.spec_from_file_location("deny_bash_reads", HERE / "deny-bash-reads.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tokens(text):
    return math.ceil(len(text) / 4)


def result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


def blocks(path, since=""):
    """Yield (record type, content block) for each block of a transcript."""
    for line in path.read_text(errors="replace").splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if since and str(record.get("timestamp", "")) < since:  # both ISO 8601, UTC
            continue
        content = (record.get("message") or {}).get("content")
        if record.get("type") in ("user", "assistant") and isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    yield record["type"], block


def audit_session(path, denier, since=""):
    """Return the numbers of one transcript."""
    calls, seen = {}, set()
    stats = {"read": [0, 0], "other": [0, 0], "Read": [0, 0], "reply": 0}
    for kind, block in blocks(path, since):
        if kind == "assistant" and block.get("type") == "tool_use" and block.get("id") not in seen:
            seen.add(block["id"])
            name = block.get("name")
            if name == "Bash":
                try:
                    is_read = denier.should_deny(block.get("input", {}).get("command", ""))
                except Exception:
                    is_read = False
                calls[block["id"]] = "read" if is_read else "other"
            elif name == "Read":
                calls[block["id"]] = "Read"
        elif kind == "assistant" and block.get("type") == "text":
            stats["reply"] += tokens(block.get("text", ""))
        elif kind == "user" and block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
            bucket = stats[calls.pop(block["tool_use_id"])]
            bucket[0] += 1
            bucket[1] += tokens(result_text(block.get("content")))
    return stats


def audit(root, since=""):
    denier = load_denier()
    total = {"read": [0, 0], "other": [0, 0], "Read": [0, 0], "reply": 0}
    sessions = []
    for path in sorted(Path(root).glob("**/*.jsonl")):
        stats = audit_session(path, denier, since)
        if since and not (stats["reply"] or any(stats[key][0] for key in ("read", "other", "Read"))):
            continue
        for key in ("read", "other", "Read"):
            total[key][0] += stats[key][0]
            total[key][1] += stats[key][1]
        total["reply"] += stats["reply"]
        sessions.append(
            {"session": path.stem, "reply_tokens": stats["reply"], "bash_read_tokens": stats["read"][1]}
        )
    total["sessions"] = len(sessions)
    return total, sessions


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("root", nargs="?", default=str(Path.home() / ".claude" / "projects"))
    parser.add_argument("--sessions", type=int, default=10)
    parser.add_argument("--since", default="", help="UTC date, YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    total, sessions = audit(args.root, args.since)
    top = sorted(sessions, key=lambda s: -s["reply_tokens"])[: args.sessions]
    if args.json:
        print(json.dumps({"total": total, "top_sessions": top}, indent=2))
        return 0
    print("sessions: %d" % total["sessions"])
    for key, label in (
        ("read", "Bash read/search/list calls"),
        ("other", "Bash other calls"),
        ("Read", "Read tool calls"),
    ):
        print("%-30s %6d calls %10d tokens" % (label, *total[key]))
    print("%-30s %6s       %10d tokens" % ("reply text", "", total["reply"]))
    print("largest replies:")
    for s in top:
        print("  %s  reply %8d  bash-read %8d" % (s["session"], s["reply_tokens"], s["bash_read_tokens"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
