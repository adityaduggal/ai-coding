#!/usr/bin/env python3
"""Create or update the branch ruleset in standards/ruleset.json for a repo.

Usage:
    gh-ruleset.py [--dry-run] <owner/repo> <branch>...

The ruleset needs a pull request and passing `lint` and `pre-commit / run`
checks, and it blocks force-push and deletion on the branches. The second check is
the shared pre-commit workflow: a commit made with --no-verify cannot be merged.
Run it after the repo has that workflow, or no pull request can merge. Only a repo admin can run it. Running
it twice gives the same result: it updates the ruleset with the same name.
--dry-run prints the JSON and calls nothing.
Env: RULESET_FILE  ruleset template, default standards/ruleset.json next to this script.
Python 3.8, no third-party dependencies.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_FILE = Path(__file__).resolve().parent.parent / "standards" / "ruleset.json"


def build(template, branches):
    body = json.loads(json.dumps(template))
    body["conditions"]["ref_name"]["include"] = [f"refs/heads/{b}" for b in branches]
    return body


def gh(*args, stdin=None):
    result = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"gh {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def apply(repo, body):
    existing = json.loads(gh("api", f"repos/{repo}/rulesets") or "[]")
    found = [r["id"] for r in existing if r["name"] == body["name"]]
    if found:
        gh("api", "-X", "PUT", f"repos/{repo}/rulesets/{found[0]}", "--input", "-", stdin=json.dumps(body))
        return "updated"
    gh("api", "-X", "POST", f"repos/{repo}/rulesets", "--input", "-", stdin=json.dumps(body))
    return "created"


def main(argv):
    args = [a for a in argv[1:] if a != "--dry-run"]
    if len(args) < 2 or "/" not in args[0]:
        print("usage: gh-ruleset.py [--dry-run] <owner/repo> <branch>...", file=sys.stderr)
        return 2
    repo, branches = args[0], args[1:]
    template = json.loads(Path(os.environ.get("RULESET_FILE", DEFAULT_FILE)).read_text())
    body = build(template, branches)
    if "--dry-run" in argv:
        print(json.dumps(body, indent=2))
        return 0
    print(f"{repo}: ruleset {apply(repo, body)} for {', '.join(branches)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
