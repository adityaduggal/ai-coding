"""Decide if the loop may start a task. Rules: docs/specs/self-improving-loop.md, "Pacing"."""

from statistics import median
from typing import Tuple

from usage import Usage

WEEK = 604800
# Part of the week that has passed, and the highest total weekly use in percent.
LINE = ((0.0, 0.0), (0.5, 25.0), (0.9, 70.0), (1.0, 90.0))

TASKS_FOR_COST = 10
DEFAULT_COST = 3.0
# The limits come in whole percent, so a small task often reads as 0.
MIN_COST = 1.0

FIVE_HOUR_LIMIT = 70
LAST_MINUTES_LIMIT = 85
LAST_MINUTES = 1800
OWNER_GROWTH = 1.0


def decide(usage: Usage, now: int, records: list) -> Tuple[bool, str]:
    """May a task start now, and why. The first rule that says no wins."""
    five, week = usage.five_hour, usage.seven_day
    if usage.overage:
        return False, "overage: paid usage is on"
    if min(five.resets_at, week.resets_at) <= now:
        return False, "stale: a limit was reset after this reading"

    cost = task_cost(records)
    line = week_line(1 - (week.resets_at - now) / WEEK)
    if week.used + cost > line:
        return False, "weekly %.0f%% + %.0f%% is above the line %.0f%%" % (week.used, cost, line)

    limit = LAST_MINUTES_LIMIT if five.resets_at - now <= LAST_MINUTES else FIVE_HOUR_LIMIT
    if five.used >= limit:
        return False, "5-hour %.0f%% is at the limit %d%%" % (five.used, limit)
    if owner_is_active(five, records):
        return False, "owner is active"
    return True, "weekly %.0f%% + %.0f%% is under the line %.0f%%" % (week.used, cost, line)


def week_line(passed: float) -> float:
    """The highest weekly use when this part (0 to 1) of the week has passed."""
    passed = min(max(passed, 0.0), 1.0)
    for (x0, y0), (x1, y1) in zip(LINE, LINE[1:]):
        if passed <= x1:
            return y0 + (y1 - y0) * (passed - x0) / (x1 - x0)
    return LINE[-1][1]


def task_cost(records: list) -> float:
    """The usual weekly use of one task, in percent."""
    costs = [record["weekly_cost"] for record in records if record["kind"] == "task"]
    if len(costs) < TASKS_FOR_COST:
        return DEFAULT_COST
    return max(median(costs[-TASKS_FOR_COST:]), MIN_COST)


def owner_is_active(five, records):
    """True when use grew since the last record: the loop did nothing in between."""
    if not records:
        return False
    last = records[-1]
    before = last["five_hour"] if last["five_hour_resets_at"] == five.resets_at else 0.0
    return five.used - before > OWNER_GROWTH
