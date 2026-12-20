import datetime
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import skip  # noqa: E402

TODAY = datetime.date(2026, 12, 21)


def active(value):
    return skip.active({"AI_CODING_SKIP": value}, TODAY)


class SkipTest(unittest.TestCase):
    def test_future_date_skips_the_step(self):
        self.assertEqual(active("sync-settings:2026-12-28"), {"sync-settings": datetime.date(2026, 12, 28)})

    def test_today_still_skips(self):
        self.assertIn("sync-settings", active("sync-settings:2026-12-21"))

    def test_past_date_does_not_skip(self):
        self.assertEqual(active("sync-settings:2026-12-20"), {})

    def test_step_without_date_does_not_skip(self):
        self.assertEqual(active("sync-settings"), {})

    def test_unknown_step_does_not_skip(self):
        self.assertEqual(active("protected-branch:2026-12-28"), {})

    def test_bad_date_does_not_skip(self):
        self.assertEqual(active("sync-settings:soon"), {})

    def test_several_steps(self):
        found = active("sync-settings:2026-12-28, sync-skills:2026-12-30")
        self.assertEqual(sorted(found), ["sync-settings", "sync-skills"])

    def test_no_variable(self):
        self.assertEqual(skip.active({}, TODAY), {})

    def test_hint_names_the_line_to_add(self):
        hint = skip.hint("sync-settings", TODAY)
        self.assertIn("AI_CODING_SKIP=sync-settings:2026-12-28", hint)
        self.assertIn(".env", hint)

    def test_the_hint_line_is_accepted(self):
        line = skip.hint("sync-skills", TODAY).split("`")[1]
        name, value = line.split("=", 1)
        self.assertIn("sync-skills", skip.active({name: value}, TODAY))


if __name__ == "__main__":
    unittest.main()
