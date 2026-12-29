#!/usr/bin/env python3
"""Print the epic that the loop may work on: the lowest number that the owner approved.

Usage:
    loop-approval.py

Rules: docs/specs/self-improving-loop.md, "Approval". Only reads from GitHub, with gh.
The owner gets a Telegram message for each accepted epic, so an approval that the
owner did not give is seen. A refused epic is named on stderr with the reason.

Exit codes: 0 an epic is approved, 1 none is, 2 an error. Python 3.8.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import approval  # noqa: E402
import notify  # noqa: E402

STEPS = """no approved epic. Only the owner approves, on the GitHub website:
1. Open the epic: https://github.com/%s/%s/issues?q=is:open+label:%s
2. Read the text. A change after the approval cancels it.
3. On the right side, open Labels and choose `%s`. If it is there already, remove it and add it again.""" % (
    approval.OWNER,
    approval.REPO,
    approval.EPIC,
    approval.LABEL,
)


def main():
    try:
        return find()
    except Exception as error:  # any failure stops the run and goes to the owner
        tell_owner("approval check stopped: %s: %s" % (type(error).__name__, error))
        return 2


def find():
    for epic in approval.candidates():
        history = approval.events(epic["number"])
        reason = approval.refusal(epic, history)
        if reason is None:
            tell_owner(
                "accepted epic #%d, approved at %s. If that was not you, remove the label `%s`"
                % (epic["number"], approval.approved_at(history), approval.LABEL)
            )
            print("approved: #%d %s" % (epic["number"], epic["title"]))
            return 0
        print("#%d is not approved: %s" % (epic["number"], reason), file=sys.stderr)
    print(STEPS)
    return 1


def tell_owner(text):
    text = "ai-coding loop: %s" % text
    print(text, file=sys.stderr)
    notify.alert(text, int(time.time()), Path.home() / ".local" / "state" / "aic-loop" / "alerts.json")


if __name__ == "__main__":
    sys.exit(main())
