#!/usr/bin/env python3
"""Push, open and merge a pull request without the owner, for an issue that the owner approved.

Usage:
    approved-pr.py open --body-file FILE [--title TITLE]   push the current branch, open a draft PR
    approved-pr.py merge PR [--check]                      merge the PR. --check only says if it may

Run it from the main checkout (~/ai-coding/scripts/approved-pr.py), so that the merged
rules decide and not those of the branch. It works only in adityaduggal/ai-coding, and
only while ai-coding.json on master has "autonomous": true.

Both need, for every issue of the branch and its commits, an approved issue
(scripts/loop-approval.py) that covers it: itself, or an epic with it in its checklist. The
`Owner files:` lines of those approved issues count together. A merge also needs: a green
CI on the exact commit, and no file of standards/autonomous.json that the line `Owner files:`
of the issue does not allow. The Claude limits do not stop a merge: scripts/loop-next.py
checks them before it starts the next session.

After a merge it comments on the issues. It ticks no box: a change of the text cancels the
approval. Then it removes the worktree and the local branch of the pull request when that
is safe, updates master in the main checkout, and starts the next session
(scripts/loop-next.py) while the approved issue is open. Leave the worktree first.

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


def load(name):
    """A script with a hyphen in its name."""
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Loaded now: the update of master after a merge changes the files.
guard = load("guard")
loop_next = load("loop-next")
worktree_check = load("worktree-check")

SLUG = "%s/%s" % (approval.OWNER, approval.REPO)
BASE = "master"
# Ignored files that a tool or the session start writes again.
REBUILT = re.compile(r"(^|/)(__pycache__|\.pytest_cache|\.ruff_cache|\.claude)/$")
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
    if not approval.autonomous():
        raise Refused('ai-coding.json on %s does not have "autonomous": true' % BASE)


def approved_issues(numbers):
    """The approved issues that cover the numbers. Each number needs one."""
    found, reasons, covered = [], [], set()
    for issue in approval.candidates():
        reason = approval.refusal(issue, approval.events(issue["number"]))
        if reason is None and autonomy.covered_numbers(issue) & set(numbers):
            found.append(issue)
            covered |= autonomy.covered_numbers(issue)
        reasons.append("#%d: %s" % (issue["number"], reason or "approved"))
    missing = [n for n in numbers if n not in covered]
    if numbers and not missing:
        return found
    raise Refused(
        "no approved issue for %s. %s"
        % (", ".join("#%d" % n for n in missing) or "a branch without an issue", "; ".join(reasons))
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
    approved_issues(autonomy.issue_numbers(branch, subjects))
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
    numbers = pr_issues(pr)
    issues = approved_issues(numbers)
    refuse_owner_files(pr, {path for each in issues for path in autonomy.allowed_files(each["body"])})
    if check_only:
        print("may merge: PR #%d for %s" % (number, names(issues)))
        return
    merge(pr)
    report(pr, numbers, issues)
    start_next(pr, [issue["number"] for issue in issues], clean_up(pr))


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


def refuse_owner_files(pr, allowed):
    path = "repos/%s/pulls/%d/files?per_page=100" % (SLUG, pr["number"])
    pages = json.loads(approval.gh("api", "--paginate", "--slurp", path))
    files = [file for page in pages for file in page]
    if len(files) != pr["changedFiles"]:
        raise Refused("the file list of PR #%d is not complete" % pr["number"])
    waiting = autonomy.owner_files(files, allowed)
    if waiting:
        raise Refused("these files wait for the owner: %s" % ", ".join(waiting))


def pr_issues(pr):
    subjects = [commit["messageHeadline"] for commit in pr["commits"]] + [pr["title"]]
    closes = {issue["number"] for issue in pr["closingIssuesReferences"]}
    return sorted(closes | set(autonomy.issue_numbers(pr["headRefName"], subjects)))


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


def names(issues):
    return ", ".join("#%d" % issue["number"] for issue in issues)


def report(pr, numbers, issues):
    text = "PR #%d is merged by `approved-pr.py`: %s" % (pr["number"], pr["title"])
    approved = [issue["number"] for issue in issues]
    for number in [n for n in numbers if n not in approved]:
        approval.gh("issue", "comment", str(number), "--repo", SLUG, "--body", text)
    note = "%s\n\nIssues: %s. No box is ticked, because an edit cancels the approval." % (
        text,
        ", ".join("#%d" % n for n in numbers),
    )
    for number in approved:
        approval.gh("issue", "comment", str(number), "--repo", SLUG, "--body", note)
    facts = [
        notify.joined("🔀 PR ", notify.number_link(SLUG, "pull", pr["number"]), ": ", pr["title"]),
        notify.joined(
            "📦 ai-coding",
            *[part for n in approved for part in (" · ", notify.number_link(SLUG, "issues", n))],
        ),
    ]
    line = "merged PR #%d for %s: %s" % (pr["number"], names(issues), pr["title"])
    notify.tell_owner(line, "merged", facts)
    print("merged: PR #%d for %s" % (pr["number"], names(issues)))


def clean_up(pr):
    """Remove what the merged branch left on this machine. Skip and return each step that is not safe."""
    problems = []
    for step in (remove_worktree, delete_branch, update_base):
        try:
            step(pr)
        except Refused as reason:
            problems.append(str(reason))
        except (OSError, subprocess.SubprocessError) as error:
            detail = (getattr(error, "stderr", None) or str(error)).strip()
            problems.append("%s: %s" % (step.__name__, detail))
    for problem in problems:
        print("not cleaned up: %s" % problem)
    return problems


def remove_worktree(pr):
    main, *linked = worktrees()
    if main[1] == pr["headRefName"]:
        raise Refused("the main checkout is on %s" % pr["headRefName"])
    for path, branch in linked:
        if branch != pr["headRefName"]:
            continue
        if Path(path).resolve() in [Path.cwd().resolve(), *Path.cwd().resolve().parents]:
            raise Refused("this command runs in the worktree %s. Leave it first" % path)
        problems = worktree_check.problems(path)
        if problems:
            raise Refused("the worktree %s stays: %s" % (path, "; ".join(problems)))
        ignored = git("-C", path, "status", "--porcelain", "--ignored").splitlines()
        private = [line[3:] for line in ignored if line[:2] == "!!" and not REBUILT.search(line[3:])]
        if private:  # git worktree remove deletes ignored files without a question
            raise Refused("the worktree %s stays, it holds ignored files: %s" % (path, ", ".join(private)))
        git("worktree", "remove", path)
        print("removed: worktree %s" % path)


def worktrees():
    """(path, branch) of each worktree. The first one is the main checkout."""
    found = []
    for block in git("worktree", "list", "--porcelain").split("\n\n"):
        lines = dict(line.partition(" ")[::2] for line in block.splitlines())
        found.append((lines["worktree"], lines.get("branch", "").replace("refs/heads/", "", 1)))
    return found


def delete_branch(pr):
    branch = pr["headRefName"]
    if not git("branch", "--list", branch):
        return
    if git("rev-parse", "refs/heads/" + branch) != pr["headRefOid"]:
        raise Refused("the branch %s has commits that are not in the pull request" % branch)
    git("branch", "-D", branch)
    print("removed: branch %s" % branch)


def update_base(pr):
    main, branch = worktrees()[0]
    if branch != BASE:
        raise Refused("the main checkout is on %s, not on %s" % (branch or "no branch", BASE))
    git("-C", main, "pull", "-q", "--ff-only", "--prune", work_remote(), BASE)
    print("updated: %s" % BASE)


def start_next(pr, numbers, problems):
    """A new session for the open rest of an approved issue. The merge is done, so a failure only informs."""
    for number in numbers:
        try:
            loop_next.record_merge(number)
        except Exception as error:
            problems = problems + ["the state of loop-next.py: %s" % error]
    closed = [issue["number"] for issue in pr["closingIssuesReferences"]]
    left = [number for number in numbers if number not in closed]
    if not left:
        print("this pull request closes %s" % ", ".join("#%d" % n for n in numbers))
    elif problems:  # an old branch stops the next session at its first step
        notify.tell_owner("no next session for #%d, clean up first: %s" % (left[0], "; ".join(problems)))
    else:
        loop_next.main([str(left[0])])  # one session at a time


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
