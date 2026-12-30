"""Rules for work that merges without the owner. No side effects: scripts/approved-pr.py does the calls.

Rules: docs/developer/loop.md, "Merge without the owner".
"""

import fnmatch
import json
import re
from pathlib import Path

import approval

STANDARD = Path(__file__).resolve().parent.parent.parent / "standards" / "autonomous.json"
DEPENDS = re.compile(r"^(?:depends on|blocked by)\b:?(.*)$", re.I | re.M)
# Each must have at least one green check, so a workflow that did not start stops the merge.
WORKFLOWS = ("CI", "Commit format", "Security", "pre-commit")
# It only opens a pull request, and fails when the repo setting does not allow that.
IGNORED = "Open PR"
PASSED = ("SUCCESS", "SKIPPED", "NEUTRAL")


def issue_numbers(branch, subjects):
    """The issues of a branch `<type>/<issue>-<slug>` and of the `(#N)` in its commit subjects."""
    numbers = {int(n) for n in re.findall(r"^[a-z]+/(\d+)-", branch)}
    return sorted(numbers | {int(n) for subject in subjects for n in re.findall(r"\(#(\d+)\)", subject)})


def covers(issue, numbers):
    """True when the issue covers each number."""
    return bool(numbers) and set(numbers) <= covered_numbers(issue)


def covered_numbers(issue):
    """The numbers that an approved issue covers: itself and, for an epic, the tasks of its checklist."""
    covered = {issue["number"]}
    if approval.EPIC in approval.label_names(issue):
        covered |= {int(n) for n in re.findall(r"^\s*[-*] \[[ xX]\] #(\d+)\b", issue["body"], re.M)}
    return covered


def check_problem(rollup):
    """Why the checks of the commit do not allow a merge, or None."""
    checks = [check for check in rollup if check.get("workflowName") != IGNORED]
    for check in checks:
        name = "%s / %s" % (check.get("workflowName"), check.get("name") or check.get("context"))
        if "conclusion" not in check:  # a commit status of another service, not a check
            if check.get("state") != "SUCCESS":
                return "the status of %s is %s" % (name, check.get("state"))
        elif check.get("status") != "COMPLETED":
            return "the check %s still runs" % name
        elif check["conclusion"] not in PASSED:
            return "the check %s is %s" % (name, check["conclusion"])
    green = {check.get("workflowName") for check in checks if check.get("conclusion") == "SUCCESS"}
    missing = [name for name in WORKFLOWS if name not in green]
    return "no green check of the workflow %s" % ", ".join(missing) if missing else None


def allowed_files(body):
    """The paths of the line `Owner files: <paths>` in an approved issue. With two such lines none counts.

    They are compared as exact names, so a wildcard or a folder allows nothing. A line that the
    owner does not see on the page, or sees as an example, does not count."""
    lines = re.findall(r"^Owner files:(.*)$", visible(body), re.M)
    return set(re.split(r"[\s,`]+", lines[0])) - {""} if len(lines) == 1 else set()


def visible(body):
    """The text without HTML comments and code blocks. One without an end hides the rest."""
    body = re.sub(r"<!--.*?(-->|\Z)", "", body, flags=re.S)
    return re.sub(r"^ {0,3}(```+|~~~+).*?(^ {0,3}\1|\Z)", "", body, flags=re.S | re.M)


def depends_on(body):
    """The issue numbers of the lines `Depends on: #N` and `Blocked by: #N`."""
    text = " ".join(DEPENDS.findall(visible(body)))
    return {int(n) for n in re.findall(r"#(\d+)", text)}


def owner_files(files, allowed=()):
    """The changed files that wait for the owner. A file that was moved counts with its old name too."""
    config = json.loads(STANDARD.read_text())
    paths = [name for file in files for name in (file["filename"], file.get("previous_filename")) if name]
    return [
        path
        for path in paths
        if matches(path, config["always_wait"])
        or path not in allowed
        and ("/" not in path or matches(path, config["wait_for_owner"]))
    ]


def matches(path, patterns):
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)
