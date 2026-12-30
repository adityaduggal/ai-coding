#!/usr/bin/env python3
"""Count tokens, web searches, page fetches and agent calls for each model, from session transcripts.

Reads every *.jsonl transcript under the given folders (default ~/.claude/projects).
A row counts when its own timestamp is in the window, so an old session that was
opened again adds only its new calls. A resumed session copies old rows: each call
id counts once, over all folders.

- tokens: for the main session and each agent type, the tokens of each model: new input,
  cache writes, cache reads and output. Each message counts once
- calls: for each tool, the model that made the call, in the main session or in a subagent
- failed: calls with an error result, such as a denied call. They are not in `calls`
- agents: for each agent type, the model that it ran on
- runs: for each agent type, model and effort, the number of runs, the largest first
  prompt and the largest prompt in tokens. Above 100k tokens Haiku costs 5 times more

Usage:
    model-usage.py [folder ...] [--days N] [--until YYYY-MM-DD] [--json]

folder   a projects folder, or the folder of one project. Give several to add them
         up, such as the one of the Windows host: /mnt/c/Users/<name>/.claude/projects
--days   length of the window in days (default 14). Days are UTC
--until  last day of the window (default today)

Python 3.8, no third-party dependencies.
"""

import argparse
import datetime
import json
import sys
from collections import Counter
from pathlib import Path

AGENT_TOOLS = ("Agent", "Task")  # Task is the old name
TOOLS = ("WebSearch", "WebFetch") + AGENT_TOOLS
PROMPT_TOKENS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
TOKEN_COLUMNS = {
    "input": "input_tokens",
    "cache_write": "cache_creation_input_tokens",
    "cache_read": "cache_read_input_tokens",
    "output": "output_tokens",
}


def main(argv):
    args = parse_args(argv)
    missing = [folder for folder in args.folders if not Path(folder).is_dir()]
    if missing:
        print("model-usage: no such folder: %s" % ", ".join(missing), file=sys.stderr)
        return 2
    since = args.until - datetime.timedelta(days=args.days - 1)
    usage = Usage(since.isoformat(), args.until.isoformat())
    for folder in args.folders:
        usage.read_folder(Path(folder))
    report = usage.report()
    print(json.dumps(report, indent=1) if args.json else as_text(report))
    return 0


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folders", nargs="*", default=[str(Path.home() / ".claude" / "projects")])
    parser.add_argument("--days", type=int, default=14)
    today = datetime.datetime.now(datetime.timezone.utc).date()
    parser.add_argument("--until", type=datetime.date.fromisoformat, default=today)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


class Usage:
    """The tokens and the web and agent calls of a window of days."""

    def __init__(self, since, until):
        self.since, self.until = since, until
        self.calls = {}  # call id: (tool, model, place, agent type)
        self.failed = set()
        self.messages = {}  # message id: (agent, model, usage)
        self.agent_models = {}  # call id: model that the agent ran on
        self.prompts = {}  # transcript name: ((agent, model, effort), prompt size of each turn)

    def read_folder(self, folder):
        for path in sorted(folder.glob("**/*.jsonl")):
            place = "subagent" if "subagents" in path.parts else "main"
            with path.open(errors="replace") as lines:
                for line in lines:
                    self.read_line(line, place)
                    self.read_usage(line, place, path.name)

    def read_line(self, line, place):
        # The text test is much faster than JSON on every line.
        if '"tool_use"' not in line and '"tool_result"' not in line:
            return
        try:
            row = json.loads(line)
            content = row["message"]["content"]
        except (ValueError, KeyError, TypeError):
            return
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and block.get("name") in TOOLS:
                self.add_call(row, block, place)
            elif block.get("type") == "tool_result":
                self.add_result(row, block)

    def read_usage(self, line, place, run):
        if '"usage"' not in line:
            return
        try:
            row = json.loads(line)
            message = row["message"]
            usage, model = message["usage"], message["model"]
        except (ValueError, KeyError, TypeError):
            return
        if not isinstance(usage, dict):
            return
        if not self.since <= row.get("timestamp", "")[:10] <= self.until:
            return
        agent = "main" if place == "main" else row.get("attributionAgent") or "unknown"
        # A message has one row for each content block: the last row has the full output.
        self.messages[message.get("id") or row.get("uuid")] = (agent, model, usage)
        if place == "subagent":
            key = (agent, model, row.get("effort") or "unknown")
            size = sum(usage.get(name) or 0 for name in PROMPT_TOKENS)
            self.prompts.setdefault(run, (key, []))[1].append(size)

    def add_call(self, row, block, place):
        if self.since <= row.get("timestamp", "")[:10] <= self.until:
            tool = "Agent" if block["name"] in AGENT_TOOLS else block["name"]
            agent = block["input"].get("subagent_type") or "general-purpose"
            self.calls[block["id"]] = (tool, row["message"].get("model", "unknown"), place, agent)

    def add_result(self, row, block):
        if block.get("is_error"):
            self.failed.add(block.get("tool_use_id"))
        details = row.get("toolUseResult")
        if isinstance(details, dict) and details.get("resolvedModel"):
            self.agent_models[block.get("tool_use_id")] = details["resolvedModel"]

    def report(self):
        good, bad, agents = Counter(), Counter(), Counter()
        for call_id, (tool, model, place, agent) in self.calls.items():
            if call_id in self.failed:
                bad[tool, model, place] += 1
                continue
            good[tool, model, place] += 1
            if tool == "Agent":
                agents[agent, self.agent_models.get(call_id, "unknown")] += 1
        return {
            "since": self.since,
            "until": self.until,
            "tokens": self.tokens(),
            "calls": [
                dict(zip(("tool", "model", "place"), key), calls=good[key], failed=bad[key])
                for key in sorted(set(good) | set(bad))
            ],
            "agents": [
                {"agent": agent, "model": model, "calls": count}
                for (agent, model), count in sorted(agents.items())
            ],
            "runs": self.runs(),
        }

    def tokens(self):
        totals = {}
        for agent, model, usage in self.messages.values():
            total = totals.setdefault((agent, model), Counter())
            total.update({column: usage.get(name) or 0 for column, name in TOKEN_COLUMNS.items()})
        return [
            {"agent": agent, "model": model, **{column: total[column] for column in TOKEN_COLUMNS}}
            for (agent, model), total in sorted(totals.items(), key=lambda item: -sum(item[1].values()))
            if sum(total.values())
        ]

    def runs(self):
        groups = {}
        for key, sizes in self.prompts.values():
            groups.setdefault(key, []).append(sizes)
        return [
            dict(
                zip(("agent", "model", "effort"), key),
                runs=len(runs),
                first_prompt=max(sizes[0] for sizes in runs),
                largest_prompt=max(max(sizes) for sizes in runs),
            )
            for key, runs in sorted(groups.items())
        ]


def as_text(report):
    lines = ["%s to %s (UTC)" % (report["since"], report["until"])]
    head = ("tokens of", "model", "input", "cache write", "cache read", "output")
    lines.append("%-32s %-22s %11s %12s %13s %11s" % head)
    for row in report["tokens"]:
        lines.append(
            "%(agent)-32s %(model)-22s %(input)11d %(cache_write)12d %(cache_read)13d %(output)11d" % row
        )
    lines.append("%-10s %-22s %-9s %6s %7s" % ("tool", "called by", "place", "calls", "failed"))
    for row in report["calls"]:
        lines.append("%(tool)-10s %(model)-22s %(place)-9s %(calls)6d %(failed)7d" % row)
    lines.append("%-32s %-22s %6s" % ("agent", "ran on", "calls"))
    for row in report["agents"]:
        lines.append("%(agent)-32s %(model)-22s %(calls)6d" % row)
    lines.append(
        "%-32s %-22s %-8s %5s %13s %15s"
        % ("agent run", "model", "effort", "runs", "first prompt", "largest prompt")
    )
    for row in report["runs"]:
        lines.append(
            "%(agent)-32s %(model)-22s %(effort)-8s %(runs)5d %(first_prompt)13d %(largest_prompt)15d" % row
        )
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
