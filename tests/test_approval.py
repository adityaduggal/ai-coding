import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "loop-approval.py"
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import approval  # noqa: E402

OWNER = "adityaduggal"
OTHER = {"login": "someone-else"}


def epic(number=12, **changes):
    node = {
        "number": number,
        "title": "Epic: docs",
        "body": "Text\n\nOwner files: rules/logs.md",
        "state": "OPEN",
        "author": {"login": OWNER},
        "labels": {"nodes": [{"name": "type:epic"}, {"name": "approved"}]},
        "userContentEdits": {"totalCount": 0, "nodes": []},
    }
    node.update(changes)
    return node


def event(kind="labeled", at="2026-12-30T10:00:00Z", actor=OWNER, app=None, label="approved"):
    return {
        "event": kind,
        "created_at": at,
        "actor": {"login": actor},
        "label": {"name": label},
        "performed_via_github_app": app,
    }


def edits(*pairs, total=None):
    nodes = [{"editor": editor, "editedAt": at} for editor, at in pairs]
    return {"totalCount": len(nodes) if total is None else total, "nodes": nodes}


class RefusalTest(unittest.TestCase):
    def assert_refused(self, words, node, events):
        self.assertIn(words, approval.refusal(node, events) or "accepted")

    def test_an_epic_that_the_owner_wrote_and_labeled_is_accepted(self):
        self.assertIsNone(approval.refusal(epic(), [event()]))

    def test_the_owner_may_edit_before_the_approval(self):
        node = epic(userContentEdits=edits(({"login": OWNER}, "2026-12-30T09:59:59Z")))
        self.assertIsNone(approval.refusal(node, [event()]))

    def test_a_label_by_another_person_is_refused(self):
        self.assert_refused("someone-else added", epic(), [event(actor="someone-else")])

    def test_a_label_by_an_app_is_refused(self):
        self.assert_refused("app", epic(), [event(app={"slug": "loop"})])

    def test_an_epic_by_another_person_is_refused(self):
        self.assert_refused("wrote", epic(author=OTHER), [event()])

    def test_a_deleted_author_is_refused(self):
        self.assert_refused("wrote", epic(author=None), [event()])

    def test_an_edit_by_another_person_is_refused(self):
        for editor in (OTHER, None):
            node = epic(userContentEdits=edits((editor, "2026-12-30T09:00:00Z")))
            self.assert_refused("edited", node, [event()])

    def test_text_changed_after_the_approval_is_refused(self):
        for at in ("2026-12-30T10:00:00Z", "2026-12-30T10:00:01Z"):
            node = epic(userContentEdits=edits(({"login": OWNER}, at)))
            self.assert_refused("after the approval", node, [event()])

    def test_a_title_changed_after_the_approval_is_refused(self):
        rename = dict(event("renamed", "2026-12-30T11:00:00Z"), label=None)
        self.assert_refused("after the approval", epic(), [event(), rename])

    def test_more_edits_than_the_answer_holds_is_refused(self):
        node = epic(userContentEdits=edits(({"login": OWNER}, "2026-12-30T09:00:00Z"), total=101))
        self.assert_refused("missing", node, [event()])

    def test_the_last_label_event_counts(self):
        removed = event("unlabeled", "2026-12-30T11:00:00Z")
        again = event(at="2026-12-30T12:00:00Z")
        by_other = event(at="2026-12-30T12:00:00Z", actor="someone-else")
        self.assertIsNone(approval.refusal(epic(), [event(), removed, again]))
        self.assert_refused("someone-else added", epic(), [event(), removed, by_other])
        self.assert_refused("removed", epic(), [event(), removed])

    def test_an_edit_before_the_second_approval_is_accepted(self):
        node = epic(userContentEdits=edits(({"login": OWNER}, "2026-12-30T11:30:00Z")))
        removed = event("unlabeled", "2026-12-30T11:00:00Z")
        self.assertIsNone(approval.refusal(node, [event(), removed, event(at="2026-12-30T12:00:00Z")]))

    def test_a_label_renamed_to_approved_is_refused(self):
        self.assert_refused("no event", epic(), [event(label="ready")])

    def test_an_issue_without_the_label_epic_is_accepted(self):
        self.assertIsNone(approval.refusal(epic(labels={"nodes": [{"name": "approved"}]}), [event()]))

    def test_each_refusal_also_holds_for_an_issue_that_is_no_epic(self):
        def issue(**changes):
            return epic(labels={"nodes": [{"name": "approved"}]}, **changes)

        late = edits(({"login": OWNER}, "2026-12-30T11:00:00Z"))
        self.assert_refused("wrote", issue(author=OTHER), [event()])
        self.assert_refused("someone-else added", issue(), [event(actor="someone-else")])
        self.assert_refused("app", issue(), [event(app={"slug": "loop"})])
        self.assert_refused("after the approval", issue(userContentEdits=late), [event()])
        self.assert_refused("removed", issue(), [event(), event("unlabeled")])

    def test_a_closed_issue_or_one_without_the_label_is_refused(self):
        self.assert_refused("open", epic(state="CLOSED"), [event()])
        self.assert_refused("approved", epic(labels={"nodes": [{"name": "type:epic"}]}), [event()])

    def test_missing_data_is_refused(self):
        for key in ("state", "author", "labels", "userContentEdits"):
            node = epic()
            del node[key]
            self.assertIsNotNone(approval.refusal(node, [event()]), key)
        for key in ("actor", "created_at", "performed_via_github_app"):
            broken = event()
            del broken[key]
            self.assertIsNotNone(approval.refusal(epic(), [broken]), key)
        self.assertIsNotNone(approval.refusal(epic(), None))


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, epics, events, code=0):
        """Run the command with a fake gh that answers from files."""
        answer = {"data": {"repository": {"issues": {"nodes": epics}}}}
        (self.home / "graphql").write_text(json.dumps(answer))
        for number, rows in events.items():
            (self.home / ("events-%d" % number)).write_text(json.dumps([rows]))
        fake = self.home / "gh"
        fake.write_text(
            '#!/bin/sh\ncase "$*" in\n*graphql*) cat "%s/graphql";;\n' % self.home
            + "".join('*issues/%d/events*) cat "%s/events-%d";;\n' % (n, self.home, n) for n in events)
            + "esac\nexit %d\n" % code
        )
        fake.chmod(0o755)
        env = dict(os.environ, HOME=str(self.home), PATH="%s:/usr/bin:/bin" % self.home, TZ="Asia/Kolkata")
        return subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, env=env)

    def test_the_lowest_number_goes_first(self):
        done = self.run_script([epic(30), epic(12)], {30: [event()], 12: [event()]})
        self.assertEqual((done.returncode, done.stdout), (0, "approved: #12 Epic: docs\n"))

    def test_a_refused_epic_is_named_and_the_next_one_is_used(self):
        done = self.run_script([epic(12, author=OTHER), epic(30)], {12: [event()], 30: [event()]})
        self.assertEqual((done.returncode, done.stdout), (0, "approved: #30 Epic: docs\n"))
        self.assertIn("#12 is not approved", done.stderr)

    def test_the_owner_is_told_about_an_accepted_epic(self):
        done = self.run_script([epic(12)], {12: [event()]})
        self.assertIn("accepted issue #12", done.stderr)
        self.assertIn("approved at 2026-12-30 15:30 IST", done.stderr)
        self.assertIn("Owner files: rules/logs.md", done.stderr)
        self.assertIn("no Telegram alert", done.stderr)

    def test_with_nothing_approved_it_gives_the_steps_for_the_owner(self):
        done = self.run_script([], {})
        self.assertEqual(done.returncode, 1)
        self.assertIn("Labels", done.stdout)
        self.assertIn("github.com/adityaduggal/ai-coding/issues", done.stdout)

    def test_a_failing_gh_is_an_error(self):
        done = self.run_script([epic(12)], {12: [event()]}, code=1)
        self.assertEqual((done.returncode, done.stdout), (2, ""))


if __name__ == "__main__":
    unittest.main()
