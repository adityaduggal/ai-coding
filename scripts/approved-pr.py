#!/usr/bin/env python3
"""Push, open and merge a pull request without the owner, for an epic that the owner approved.

Usage:
    approved-pr.py open --body-file FILE [--title TITLE]   push the current branch, open a draft PR
    approved-pr.py merge PR [--check]                      merge the PR. --check only says if it may

Run it from the main checkout (~/ai-coding/scripts/approved-pr.py), so that the merged
rules decide and not those of the branch. It works only in adityaduggal/ai-coding, and
only while ai-coding.json on master has "autonomous": true.

Both need an approved epic (scripts/loop-approval.py) that lists every issue of the
branch and its commits. A merge also needs: a green CI on the exact commit, no file
of standards/autonomous.json, and room in the Claude limits (scripts/loop-usage.py).

After a merge it comments on the issues and the epic. It ticks no box: a change of the
epic text cancels the approval.

Exit codes: 0 done, 1 refused with the reason, 2 an error. Python 3.8.
"""

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
import approval  # noqa: E402
import autonomy  # noqa: E402
import notify  # noqa: E402

spec = importlib.util.spec_from_file_location("guard", HERE / "guard.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

SLUG = "%s/%s" % (approval.OWNER, approval.REPO)
BASE = "master"
MAX_COMMITS = 100  # gh gives no more
PR_FIELDS = (
    "number,title,state,isDraft,baseRefName,headRefName,headRefOid,isCrossRepository,mergeable,"
    "changedFiles,commits,closingIssuesReferences,statusCheckRollup"
)


class Refused(Exception):
    """The rules do not allow it. The text is the reason."""


def main(argv):
    args = parse_args(argv)
    try:
        require_flag()
        if args.command == "open":
            open_pr(args.title, Path(args.body_file))
        else:
            merge_pr(args.pr, args.check)
        return 0
    except Refused as reason:
        print("refused: %s" % reason)
        return 1
    except Exception as error:  # any failure goes to the owner
        detail = (getattr(error, "stderr", None) or str(error)).strip()
        notify.tell_owner("approved-pr.py stopped: %s: %s" % (type(error).__name__, detail))
        return 2


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command")
    commands.required = True
    opening = commands.add_parser("open")
    opening.add_argument("--body-file", required=True)
    opening.add_argument("--title")
    merging = commands.add_parser("merge")
    merging.add_argument("pr", type=int)
    merging.add_argument("--check", action="store_true")
    return parser.parse_args(argv)


def require_flag():
    """Read the flag from GitHub: the local file may be the one of a branch."""
    path = "repos/%s/contents/ai-coding.json?ref=%s" % (SLUG, BASE)
    policy = json.loads(approval.gh("api", "-H", "Accept: application/vnd.github.raw+json", path))
    if policy.get("autonomous") is not True:
        raise Refused('ai-coding.json on %s does not have "autonomous": true' % BASE)


def approved_epic(numbers):
    """The approved epic that lists all the issues."""
    reasons = []
    for epic in approval.candidates():
        reason = approval.refusal(epic, approval.events(epic["number"]))
        if reason is None and autonomy.covers(epic, numbers):
            return epic
        reasons.append("#%d: %s" % (epic["number"], reason or "it does not list all of these issues"))
    raise Refused(
        "no approved epic for %s. %s"
        % (", ".join("#%d" % n for n in numbers) or "a branch without an issue", "; ".join(reasons))
    )


def open_pr(title, body):
    remote = work_remote()
    branch = git("symbolic-ref", "--short", "HEAD")
    if not re.match(r"[a-z]+/\d+-", branch):
        raise Refused("the branch %s is not named <type>/<issue>-<slug>" % branch)
    if git("status", "--porcelain"):
        raise Refused("some changes are not committed")
    git("fetch", "-q", remote, BASE)
    subjects = git("log", "--reverse", "--format=%s", "FETCH_HEAD..HEAD").splitlines()
    if not subjects:
        raise Refused("the branch has no commits of its own")
    title = title or subjects[0]
    approved_epic(autonomy.issue_numbers(branch, subjects))
    if guard.check_no_pii(["gh", title, "--body-file", str(body.resolve())], "."):
        raise Refused("the title or the body holds a secret or a personal number")
    git("push", "-q", "-u", remote, "HEAD:refs/heads/" + branch)
    found = json.loads(
        approval.gh("pr", "list", "--repo", SLUG, "--head", branch, "--state", "open", "--json", "number")
    )
    if found:
        print("pushed: %s, PR #%d" % (branch, found[0]["number"]))
        return
    target = ["--repo", SLUG, "--base", BASE, "--head", branch]
    text = ["--title", title, "--body-file", str(body.resolve())]
    print("opened: %s" % approval.gh("pr", "create", "--draft", *target, *text).strip())


def work_remote():
    """The remote of the repo in the current folder. Another repo is refused."""
    for name in git("remote").splitlines():
        if re.search(r"[:/]%s(\.git)?/?$" % re.escape(SLUG), git("remote", "get-url", name)):
            return name
    raise Refused("this script only works in %s" % SLUG)


def git(*args):
    done = subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True, timeout=90, stdin=subprocess.DEVNULL
    )
    return done.stdout.strip()


def merge_pr(number, check_only):
    pr = json.loads(approval.gh("pr", "view", str(number), "--repo", SLUG, "--json", PR_FIELDS))
    problem = state_problem(pr) or autonomy.check_problem(pr["statusCheckRollup"])
    if problem:
        raise Refused("PR #%d: %s" % (number, problem))
    refuse_owner_files(pr)
    numbers = pr_issues(pr)
    epic = approved_epic(numbers)
    limits = usage_problem()  # last, because it makes a small Claude call
    if limits:
        raise Refused("the Claude limits: %s" % limits)
    if check_only:
        print("may merge: PR #%d for epic #%d" % (number, epic["number"]))
        return
    merge(pr)
    report(pr, numbers, epic)


def state_problem(pr):
    if pr["state"] != "OPEN":
        return "it is not open"
    if pr["baseRefName"] != BASE:
        return "it does not go to %s" % BASE
    if pr["isCrossRepository"]:
        return "it comes from a fork"
    if pr["mergeable"] != "MERGEABLE":
        return "GitHub says %s. Update the branch, or try again in a minute" % pr["mergeable"]
    if len(pr["commits"]) >= MAX_COMMITS:
        return "it has too many commits to check"
    return None


def refuse_owner_files(pr):
    path = "repos/%s/pulls/%d/files?per_page=100" % (SLUG, pr["number"])
    pages = json.loads(approval.gh("api", "--paginate", "--slurp", path))
    files = [file for page in pages for file in page]
    if len(files) != pr["changedFiles"]:
        raise Refused("the file list of PR #%d is not complete" % pr["number"])
    waiting = autonomy.owner_files(files)
    if waiting:
        raise Refused("these files wait for the owner: %s" % ", ".join(waiting))


def pr_issues(pr):
    subjects = [commit["messageHeadline"] for commit in pr["commits"]] + [pr["title"]]
    closes = {issue["number"] for issue in pr["closingIssuesReferences"]}
    return sorted(closes | set(autonomy.issue_numbers(pr["headRefName"], subjects)))


def usage_problem():
    """The line of loop-usage.py when it says no, else None."""
    done = subprocess.run(
        [sys.executable, str(HERE / "loop-usage.py")], capture_output=True, text=True, timeout=120
    )
    return None if done.returncode == 0 else (done.stdout or done.stderr).strip() or "unknown"


def merge(pr):
    """Mark it ready and merge the commit that was checked. GitHub refuses when the branch moved."""
    number = str(pr["number"])
    if pr["isDraft"]:
        approval.gh("pr", "ready", number, "--repo", SLUG)
    try:
        approval.gh(
            "pr", "merge", number, "--repo", SLUG, "--squash", "--match-head-commit", pr["headRefOid"]
        )
    except Exception:
        if pr["isDraft"]:
            approval.gh("pr", "ready", number, "--repo", SLUG, "--undo")
        raise


def report(pr, numbers, epic):
    text = "PR #%d is merged by `approved-pr.py`: %s" % (pr["number"], pr["title"])
    for number in [n for n in numbers if n != epic["number"]]:
        approval.gh("issue", "comment", str(number), "--repo", SLUG, "--body", text)
    note = "%s\n\nIssues: %s. No box is ticked, because an edit cancels the approval." % (
        text,
        ", ".join("#%d" % n for n in numbers),
    )
    approval.gh("issue", "comment", str(epic["number"]), "--repo", SLUG, "--body", note)
    notify.tell_owner("merged PR #%d for epic #%d: %s" % (pr["number"], epic["number"], pr["title"]))
    print("merged: PR #%d for epic #%d" % (pr["number"], epic["number"]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
