"""Rules for work that merges without the owner. No side effects: scripts/approved-pr.py does the calls.

Rules: docs/developer/loop.md, "Merge without the owner".
"""

import fnmatch
import json
import re
from pathlib import Path

STANDARD = Path(__file__).resolve().parent.parent.parent / "standards" / "autonomous.json"
# Each must have at least one green check, so a workflow that did not start stops the merge.
WORKFLOWS = ("CI", "Commit format", "Security", "pre-commit")
# It only opens a pull request, and fails when the repo setting does not allow that.
IGNORED = "Open PR"
PASSED = ("SUCCESS", "SKIPPED", "NEUTRAL")


def issue_numbers(branch, subjects):
    """The issues of a branch `<type>/<issue>-<slug>` and of the `(#N)` in its commit subjects."""
    numbers = {int(n) for n in re.findall(r"^[a-z]+/(\d+)-", branch)}
    return sorted(numbers | {int(n) for subject in subjects for n in re.findall(r"\(#(\d+)\)", subject)})


def covers(epic, numbers):
    """True when each issue is the epic itself, or starts a task of its checklist."""
    tasks = {int(n) for n in re.findall(r"^\s*[-*] \[[ xX]\] #(\d+)\b", epic["body"], re.M)}
    return bool(numbers) and set(numbers) <= tasks | {epic["number"]}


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


def owner_files(files):
    """The changed files that wait for the owner. A file that was moved counts with its old name too."""
    patterns = json.loads(STANDARD.read_text())["wait_for_owner"]
    paths = [name for file in files for name in (file["filename"], file.get("previous_filename")) if name]
    return [
        path
        for path in paths
        if "/" not in path or any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)
    ]
