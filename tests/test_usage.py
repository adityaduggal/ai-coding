import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import usage  # noqa: E402

FIXTURE = (ROOT / "tests" / "fixtures" / "rate_limit_event.jsonl").read_text().splitlines()


def event(change):
    """The event line of the fixture after change(rate_limit_info)."""
    data = json.loads(FIXTURE[-1])
    change(data["rate_limit_info"])
    return json.dumps(data)


class ParseTest(unittest.TestCase):
    def test_reads_both_windows_in_percent(self):
        result = usage.parse(FIXTURE)
        self.assertAlmostEqual(result.five_hour.used, 10.0)
        self.assertEqual(result.five_hour.resets_at, 1798585800)
        self.assertAlmostEqual(result.seven_day.used, 3.0)
        self.assertEqual(result.seven_day.resets_at, 1798617600)
        self.assertIs(result.overage, False)

    def test_uses_the_last_event(self):
        later = event(lambda info: info["unifiedWindows"]["five_hour"].update(utilization=0.4))
        self.assertAlmostEqual(usage.parse(FIXTURE + [later]).five_hour.used, 40.0)

    def test_percent_has_no_float_noise(self):
        line = event(lambda info: info["unifiedWindows"]["five_hour"].update(utilization=0.07))
        self.assertEqual(usage.parse([line]).five_hour.used, 7.0)

    def test_reports_overage(self):
        line = event(lambda info: info.update(isUsingOverage=True))
        self.assertIs(usage.parse([line]).overage, True)

    def test_no_event_is_an_error(self):
        for lines in ([], FIXTURE[:2], ["[]", "3"]):
            with self.subTest(lines=lines), self.assertRaises(usage.UsageError):
                usage.parse(lines)

    def test_malformed_event_is_an_error(self):
        changes = {
            "no info windows": lambda info: info.pop("unifiedWindows"),
            "no seven_day": lambda info: info["unifiedWindows"].pop("seven_day"),
            "null use": lambda info: info["unifiedWindows"]["five_hour"].update(utilization=None),
            "text use": lambda info: info["unifiedWindows"]["five_hour"].update(utilization="0.1"),
            "NaN use": lambda info: info["unifiedWindows"]["seven_day"].update(utilization=float("nan")),
            "no reset": lambda info: info["unifiedWindows"]["seven_day"].pop("resetsAt"),
        }
        for name, change in changes.items():
            with self.subTest(name), self.assertRaises(usage.UsageError):
                usage.parse([event(change)])


if __name__ == "__main__":
    unittest.main()
