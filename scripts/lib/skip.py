"""Steps the user skipped for a set time with AI_CODING_SKIP in .env.

AI_CODING_SKIP=<step>:<YYYY-MM-DD>,<step>:<YYYY-MM-DD>. A step is skipped
through the end of its date. A step that is not in standards/skippable.json,
has no date or a bad date, or is past its date, is not skipped. Only the user
sets the variable: the guard denies an agent edit of it.

Python 3.8, no third-party dependencies.
"""

import datetime
import json
from pathlib import Path

VARIABLE = "AI_CODING_SKIP"
DAYS = 7
STEPS = json.loads(
    (Path(__file__).resolve().parent.parent.parent / "standards" / "skippable.json").read_text()
)["steps"]


def active(values, today=None):
    """{step: last day} for each valid, unexpired entry in values[AI_CODING_SKIP]."""
    today = today or datetime.date.today()
    found = {}
    for entry in values.get(VARIABLE, "").split(","):
        step, _, day = entry.strip().partition(":")
        try:
            last = datetime.date.fromisoformat(day)
        except ValueError:
            continue
        if step in STEPS and last >= today:
            found[step] = last
    return found


def hint(step, today=None):
    """The sentence that tells the user how to skip step for DAYS days."""
    day = (today or datetime.date.today()) + datetime.timedelta(days=DAYS)
    return "To skip it until %s, the user adds `%s=%s:%s` to .env" % (day, VARIABLE, step, day)
