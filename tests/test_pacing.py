import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import pacing  # noqa: E402
from usage import Usage, Window  # noqa: E402

NOW = 1_800_000_000
FIVE_HOUR_RESET = NOW + 9000
HALF_WEEK = NOW + pacing.WEEK // 2


def reading(five=10.0, week=0.0, five_reset=FIVE_HOUR_RESET, week_reset=HALF_WEEK, overage=False):
    return Usage(Window(five, five_reset), Window(week, week_reset), overage)


def record(kind="check", five=10.0, five_reset=FIVE_HOUR_RESET, **extra):
    data = {
        "at": NOW - 1800,
        "kind": kind,
        "five_hour": five,
        "five_hour_resets_at": five_reset,
        "seven_day": 0.0,
        "seven_day_resets_at": HALF_WEEK,
    }
    data.update(extra)
    return data


def tasks(count, cost):
    return [record("task", weekly_cost=cost) for _ in range(count)]


class WeekLineTest(unittest.TestCase):
    def test_line(self):
        expected = {0: 0, 0.5: 25, 0.7: 47.5, 0.9: 70, 0.95: 80, 1: 90, -1: 0, 2: 90}
        for passed, percent in expected.items():
            with self.subTest(passed=passed):
                self.assertAlmostEqual(pacing.week_line(passed), percent)


class TaskCostTest(unittest.TestCase):
    def test_default_until_there_are_ten_tasks(self):
        self.assertEqual(pacing.task_cost(tasks(9, 8.0)), 3.0)
        self.assertEqual(pacing.task_cost(tasks(9, 8.0) + [record()]), 3.0)

    def test_median_of_the_last_ten_tasks(self):
        self.assertEqual(pacing.task_cost(tasks(10, 4.0)), 4.0)
        self.assertEqual(pacing.task_cost(tasks(10, 9.0) + tasks(10, 4.0)), 4.0)

    def test_never_under_one_percent(self):
        self.assertEqual(pacing.task_cost(tasks(10, 0.0)), 1.0)


class DecideTest(unittest.TestCase):
    def assert_starts(self, usage, records=()):
        start, reason = pacing.decide(usage, NOW, list(records))
        self.assertTrue(start, reason)

    def assert_stops(self, prefix, usage, records=()):
        start, reason = pacing.decide(usage, NOW, list(records))
        self.assertFalse(start, reason)
        self.assertTrue(reason.startswith(prefix), reason)

    def test_weekly_line_with_the_cost_of_the_task(self):
        self.assert_starts(reading(week=22.0))
        self.assert_stops("weekly", reading(week=23.0))

    def test_five_hour_limit(self):
        self.assert_starts(reading(five=69.0))
        self.assert_stops("5-hour", reading(five=70.0))

    def test_five_hour_limit_is_higher_at_the_end_of_the_window(self):
        self.assert_starts(reading(five=84.0, five_reset=NOW + 1800))
        self.assert_stops("5-hour", reading(five=85.0, five_reset=NOW + 1800))
        self.assert_stops("5-hour", reading(five=84.0, five_reset=NOW + 1801))

    def test_overage(self):
        self.assert_stops("overage", reading(overage=True))

    def test_reading_from_before_a_reset(self):
        self.assert_stops("stale", reading(five_reset=NOW))
        self.assert_stops("stale", reading(week_reset=NOW))

    def test_owner_is_active_when_use_grew(self):
        self.assert_starts(reading(five=11.0), [record(five=10.0)])
        self.assert_stops("owner", reading(five=12.0), [record(five=10.0)])

    def test_use_after_a_loop_task_is_not_the_owner(self):
        self.assert_starts(
            reading(five=30.0), [record(five=10.0), record("task", five=30.0, weekly_cost=1.0)]
        )

    def test_new_window_starts_from_zero(self):
        old = record(five=60.0, five_reset=NOW - 100)
        self.assert_starts(reading(five=1.0), [old])
        self.assert_stops("owner", reading(five=2.0), [old])


if __name__ == "__main__":
    unittest.main()
