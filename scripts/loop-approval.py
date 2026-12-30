#!/usr/bin/env python3
"""Print the issue to work on without the owner: the lowest number that the owner approved.

Usage:
    loop-approval.py

Rules: docs/specs/approved-issues.md, "Approval". Only reads from GitHub, with gh.
The owner gets a Telegram message for each accepted issue, so an approval that the
owner did not give is seen. A refused issue is named on stderr with the reason.

Exit codes: 0 an issue is approved, 1 none is, 2 an error. Python 3.8.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import approval  # noqa: E402
import autonomy  # noqa: E402
import notify  # noqa: E402

STEPS = """no approved issue. Only the owner approves, on the GitHub website:
1. Open the issue: https://github.com/%s/%s/issues
2. Read the text. A change after the approval cancels it.
3. On the right side, open Labels and choose `%s`. If it is there already, remove it and add it again.""" % (
    approval.OWNER,
    approval.REPO,
    approval.LABEL,
)


def main():
    try:
        return find()
    except Exception as error:  # any failure stops the run and goes to the owner
        notify.tell_owner("approval check stopped: %s: %s" % (type(error).__name__, error))
        return 2


def find():
    for issue in approval.candidates():
        history = approval.events(issue["number"])
        reason = approval.refusal(issue, history)
        if reason is None:
            allowed = ", ".join(sorted(autonomy.allowed_files(issue["body"]))) or "none"
            at = notify.local_time(approval.approved_at(history))
            slug = "%s/%s" % (approval.OWNER, approval.REPO)
            facts = [
                notify.joined("🔗 ", notify.number_link(slug, "issues", issue["number"]), ", approved ", at),
                "Owner files: %s" % allowed,
                "Added on: GitHub",
                "If that was not you, remove the label %s" % approval.LABEL,
            ]
            notify.tell_owner(
                "accepted issue #%d, approved at %s. Owner files: %s. If that was not you, remove the label `%s`"
                % (issue["number"], at, allowed, approval.LABEL),
                "approval",
                facts,
            )
            print("approved: #%d %s" % (issue["number"], issue["title"]))
            return 0
        print("#%d is not approved: %s" % (issue["number"], reason), file=sys.stderr)
    print(STEPS)
    return 1


if __name__ == "__main__":
    sys.exit(main())
