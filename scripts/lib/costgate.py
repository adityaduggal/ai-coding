"""Ask or deny before an expensive model writes files or starts a dearer agent (docs/specs/agent-cost.md).

guard.py gives the changed lines of a write, this module decides. The state of a session
is one small file in the temp folder: the lines written per issue, the yes of the owner,
the questions that wait for it and the answer of GitHub about the approval.
"""

import collections
import json
import re
import tempfile
import time
from pathlib import Path

import agentinfo

FREE_LINES = 20
FREE_AGENTS = ("thinker", "reviewer", "Plan")  # plan and review
OPUS_LINE = re.compile(r"^Models:\s*opus\b", re.M | re.I)
FRESH_SECONDS = 300  # then GitHub is asked again: the owner may have approved or changed the issue
GH_SECONDS = 8  # for each call: the answer must come before the time limit of the hook

Issue = collections.namedtuple("Issue", "repo number")  # number is None on a branch without one


class State:
    def __init__(self, session):
        name = re.sub(r"[^A-Za-z0-9_-]", "_", str(session))
        self.path = Path(tempfile.gettempdir()) / "ai-coding-cost" / (name + ".json")
        try:
            self.data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.data = {}

    def part(self, key):
        return self.data.setdefault(key, {})

    def save(self):
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(self.data))


def verdict(body):
    """The answer for one issue. `body` is the text of an approved issue, else None."""
    if body is None:
        return "ask"
    return "allow" if OPUS_LINE.search(body) else "deny"


def approved_body(number):
    """Text of the issue of ai-coding when the owner approved it, else None. Raises without an answer."""
    import approval  # calls GitHub, so only when a rule fires

    approval.TIMEOUT = GH_SECONDS
    for issue in approval.candidates():
        if issue["number"] == number and not approval.refusal(issue, approval.events(number)):
            return issue["body"]
    return None


def answer(state, key, number, now):
    """The verdict for an issue, kept for FRESH_SECONDS."""
    known = state.part("verdict").get(key)
    if known and now - known[1] < FRESH_SECONDS:
        return known[0]
    try:
        found = verdict(approved_body(number))
    except Exception:  # no answer of GitHub: ask the owner, and try again next time
        return "ask"
    state.part("verdict")[key] = [found, now]
    state.save()
    return found


def may_cost(data):
    """False when no write of this caller costs more than the rules give."""
    return (
        agentinfo.rank(data.get("model")) >= agentinfo.EXPENSIVE
        and data.get("agent_type") not in FREE_AGENTS
        and data.get("permission_mode") != "plan"
    )


def resolve(data, state, issue, tooling, what):
    """(action, reason) for a call that costs more than the rules give."""
    key = "%s#%s" % (issue.repo, issue.number or "-")
    if state.part("granted").get(key):
        return "allow", ""
    found = "ask"
    if issue.number and tooling:
        found = answer(state, key, int(issue.number), time.time())
    if found == "allow":
        return "allow", ""
    if found == "deny":
        return "deny", (
            "[model-cost] %s. Issue #%s is approved: use the model of the rules (the agent builder, "
            "Sonnet, for code). Only the line `Models: opus` in the issue text allows more."
            % (what, issue.number)
        )
    if data.get("tool_use_id"):
        state.part("waiting")[data["tool_use_id"]] = key
        state.save()
    return "ask", (
        "[model-cost] %s. The agent builder (Sonnet) costs less. A yes lasts until the end of this "
        "session%s." % (what, " for issue #%s" % issue.number if issue.number else "")
    )


def write_gate(data, lines, issue, tooling):
    """`lines` are the changed lines of files in a repo."""
    if not lines or not may_cost(data):
        return "allow", ""
    state = State(data.get("session_id"))
    key = "%s#%s" % (issue.repo, issue.number or "-")
    total = state.part("lines").get(key, 0) + lines
    if not data.get("agent_id") and total <= FREE_LINES:
        state.part("lines")[key] = total
        state.save()
        return "allow", ""
    what = "%s would write %d lines of a repo" % (agentinfo.short(data.get("model")), lines)
    return resolve(data, state, issue, tooling, what)


def agent_gate(data, issue, tooling):
    tool_input = data.get("tool_input", {})
    kind = tool_input.get("subagent_type") or "general-purpose"
    # a fork runs on the model of the caller and its writes are gated. Plan and review may use Opus
    if kind == "fork" or data.get("agent_type") in FREE_AGENTS or data.get("permission_mode") == "plan":
        return "allow", ""
    model = agentinfo.defined(kind)[0]
    # a plugin agent is not in standards/agents.yml, so its own file does not raise the limit
    allowed = (None if ":" in kind else model) or ("opus" if kind in FREE_AGENTS else "sonnet")
    wanted = tool_input.get("model") or model or data.get("model")
    if agentinfo.rank(wanted) <= agentinfo.rank(allowed):
        return "allow", ""
    what = "%s would run on %s, the rules give it %s" % (
        kind,
        agentinfo.short(wanted),
        agentinfo.short(allowed),
    )
    return resolve(data, State(data.get("session_id")), issue, tooling, what)


def record_yes(data):
    """PostToolUse: the tool ran, so the owner said yes to the question."""
    state = State(data.get("session_id"))
    key = state.part("waiting").pop(data.get("tool_use_id") or "", None)
    if key:
        state.part("granted")[key] = True
        state.save()
