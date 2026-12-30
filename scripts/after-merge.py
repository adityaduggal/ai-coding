#!/usr/bin/env python3
"""After a pull request is merged: list the issues and the epic to update.

The rule is in rules/gh-workflow.md (steps 7 and 8). The agent runs this once the
user has merged the PR, then:

- comments on each linked issue with the PR link and what is done
- ticks the finished tasks, and closes an issue when all its tasks are done
- updates the epic: ticks the sub-issue and adds a progress comment
- removes the merged worktree and branch, updates the base branch and writes the
  global settings (scripts/lib/cleanup.py). A step that is not safe is skipped and
  named, and for a branch that stays it prints the commands for the user: `gh poi`
  when that gh extension is installed, else the commands for this branch
- suggests the next issues and the command for a new session (scripts/next-issue.py).
  It starts nothing
- reminds the user to set up Telegram, until ~/.config/aic-loop/telegram.env exists
- asks the user to run /clear, because a new issue rarely needs this context

Usage:
    after-merge.py <pr number>

Lists the issues the PR closes or mentions (#N in the title or body), each with
its state and its number of unchecked tasks, and the epic of each issue (an
epic is an issue with the label type:epic, mentioned in the PR or in an issue
body). Exits 0, 1 when the PR is not merged, 2 when gh fails or no PR is given.
Set AFTER_MERGE_GH to use another gh binary (for tests).
Python 3.8, no third-party dependencies.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import cleanup  # noqa: E402
import notify  # noqa: E402
import poi  # noqa: E402

EPIC = "type:epic"
APPROVED = "approved"
OPEN_TASK = re.compile(r"^\s*- \[ \]", re.M)
REFERENCE = re.compile(r"(?<![\w/])#(\d+)\b")


def gh_json(*args):
    """Parsed JSON from gh, or None when gh fails."""
    try:
        result = subprocess.run(
            [os.environ.get("AFTER_MERGE_GH", "gh"), *args], capture_output=True, text=True, timeout=60
        )
        return json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def load_script(name):
    """A script with a hyphen in its name is loaded by path."""
    path = Path(__file__).resolve().parent / (name + ".py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_finish_commands():
    return load_script("finish-commands")


def print_next_issues(closed):
    """The issues that the PR closes count as closed, also when GitHub still lists them."""
    next_issue = load_script("next-issue")
    found = gh_json("issue", "list", "--state", "open", "--limit", "500", "--json", next_issue.FIELDS)
    if found is None:
        print("Next issue: gh could not list the issues. Run next-issue.py later.")
        return
    print("\n".join(next_issue.report(found, set(closed))))


def clean_up(pr):
    """Do each safe cleanup step, then write the global settings from the updated ai-coding."""
    if pr.get("headRefName") and load_finish_commands().git("rev-parse", "--git-dir").returncode == 0:
        cleanup.run(pr, ".", cleanup.load_check())
    script = Path(__file__).resolve().parent / "sync-settings.py"
    try:
        done = subprocess.run(
            [sys.executable, str(script), "--global"], capture_output=True, text=True, timeout=60
        )
        print(done.stdout.strip() if done.returncode == 0 else "not synced: " + done.stderr.strip())
    except (OSError, subprocess.TimeoutExpired) as error:
        print("not synced: %s" % error)


def print_cleanup(branch):
    """Commands to remove the merged branch and its worktree. Prints only."""
    finish = load_finish_commands()
    has_branch = (
        bool(branch)
        and finish.git("rev-parse", "--verify", "--quiet", "refs/heads/" + branch).returncode == 0
    )
    if branch and not has_branch:
        print("Cleanup: no local branch %s is left. The user has nothing to run." % branch)
        return
    path = finish.worktree_of(branch) if has_branch else None
    main_path = finish.main_checkout()
    if path and Path(path).resolve() == Path(main_path).resolve():
        path = None
    has_poi = poi.installed(os.environ.get("AFTER_MERGE_GH", "gh"))
    print("Cleanup: the user runs these from the main checkout, in a second terminal:")
    print("cd %s" % main_path)
    if path:
        if not has_poi:
            print("python3 scripts/worktree-check.py %s" % path)
        print("# end the Claude session that owns the worktree: it locks the worktree")
    if has_poi:
        clean = poi.clean_command(finish.load_check(), path) if path else None
        if clean:
            print(clean)
        if poi.warning(main_path):
            print(poi.warning(main_path))
        print("gh poi")
    else:
        if path:
            print("git worktree remove %s" % path)
        if has_branch:
            print("git branch -D %s" % branch)
        print(
            "# one step instead: %s, then gh poi (merged branches and their clean, unlocked worktrees)"
            % poi.INSTALL
        )
    print("git fetch --prune && git pull")


def print_telegram_reminder():
    """Without the file, an error in the loop reaches nobody."""
    if (Path.home() / ".config" / "aic-loop" / "telegram.env").exists():
        return
    script = Path(__file__).resolve().parent / "setup-telegram.py"
    print(
        "Remind the user: Telegram alerts are not set up on this machine. In their own terminal they run: "
        "python3 %s. Never ask for the bot token in chat." % script
    )


def tell_merged(pr, numbers):
    """The owner merged it. approved-pr.py sends its own message for its merges."""
    if not notify.credentials():
        return
    url = pr["url"]
    repo = url.split("/")[-3]
    facts = [
        "📦 %s%s" % (repo, "".join(" · #%d" % n for n in numbers)),
        notify.joined("🔀 PR ", notify.link(url, "#%d" % pr["number"]), ": ", pr["title"]),
        "🏁 Merged",
    ]
    slug = "/".join(url.split("/")[3:5])
    line = load_script("wait-alert").worker_line(slug, pr.get("headRefName") or "")
    facts += [line] if line else []
    state = Path.home() / ".local" / "state" / "aic-loop" / "alerts.json"
    notify.alert(notify.compose("merged", facts), int(time.time()), state)


def get_issue(number):
    return gh_json("issue", "view", str(number), "--json", "number,title,state,labels,body,url")


def is_epic(issue):
    return has_label(issue, EPIC)


def has_label(issue, name):
    return name in [label["name"] for label in issue["labels"]]


def describe(issue, kind):
    tasks = len(OPEN_TASK.findall(issue.get("body") or ""))
    notes = [kind] + (["epic"] if is_epic(issue) else [])
    notes += ["approved: do not edit it"] if has_label(issue, APPROVED) else []
    return "  #%d %s (%s)  %s  open tasks: %d" % (
        issue["number"],
        issue["state"].lower(),
        ", ".join(notes),
        issue["title"],
        tasks,
    )


def main(argv):
    if len(argv) < 2 or not argv[1].isdigit():
        print("usage: after-merge.py <pr number>")
        return 2
    number = int(argv[1])
    pr = gh_json(
        "pr",
        "view",
        str(number),
        "--json",
        "number,title,body,state,mergedAt,mergeCommit,url,closingIssuesReferences,headRefName,headRefOid,baseRefName",
    )
    if pr is None:
        print("gh could not read PR #%d: is gh logged in, and is the number right?" % number)
        return 2
    if pr["state"] != "MERGED":
        print(
            "PR #%d is not merged (%s): update the issues after the user merges it"
            % (number, pr["state"].lower())
        )
        return 1
    text = "%s\n%s" % (pr["title"], pr.get("body") or "")
    closing = [ref["number"] for ref in pr.get("closingIssuesReferences") or []]
    numbers = closing + [
        int(n) for n in REFERENCE.findall(text) if int(n) not in closing and int(n) != number
    ]
    issues = {}
    for n in numbers:
        found = get_issue(n)
        if found:
            issues[n] = (found, "closes" if n in closing else "refs")
    epics = {}
    for n, (found, _) in list(issues.items()):
        for ref in REFERENCE.findall(found.get("body") or ""):
            ref = int(ref)
            if ref in issues or ref in epics or ref == number:
                continue
            parent = get_issue(ref)
            if parent and is_epic(parent):
                epics[ref] = (parent, "epic of #%d" % n)
    sha = (pr.get("mergeCommit") or {}).get("oid", "")[:7]
    print("PR #%d merged %s (%s): %s" % (number, (pr.get("mergedAt") or "")[:10], sha, pr["title"]))
    print("Linked issues:")
    for found, kind in list(issues.values()) + list(epics.values()):
        print(describe(found, kind))
    print("Update now:")
    print(
        '- On each issue: gh issue comment N --body "Merged in PR #%d: <what is done, what is left>". Tick the finished tasks in the body. Close the issue when all its tasks are done.'
        % number
    )
    print(
        "- On each epic: tick the sub-issue this PR finished, and comment the progress. Keep the epic open until all its sub-issues are done."
    )
    if any(has_label(found, APPROVED) for found, _ in list(issues.values()) + list(epics.values())):
        print("- An edit of an approved issue cancels the approval: tick no box there, only comment.")
    print_next_issues(closing)
    print_telegram_reminder()
    tell_merged(pr, list(issues))
    clean_up(pr)
    print_cleanup(pr.get("headRefName"))
    print(
        "Then stop. Ask the user to run /clear, and start nothing new until they do or say `continue without clear`: a long context costs tokens on every message."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
