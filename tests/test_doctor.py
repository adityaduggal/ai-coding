import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
spec = importlib.util.spec_from_file_location("doctor", ROOT / "scripts" / "doctor.py")
doctor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doctor)

VALUES = {"SITE": "dev.local", "FRAPPE_MAJOR": "13", "NODE_VERSION": "14.21", "BENCH_PATH": ""}


def fake_run(outputs):
    """A run() that answers by the first matching word in the command."""

    def run(args, cwd=None):
        text = " ".join(args)
        for key, out in outputs.items():
            if key in text:
                return out
        return None

    return run


class Ctx:
    """A bench with a site and an app, in a temp dir."""

    def __init__(self, tmp):
        self.bench = Path(tmp) / "bench"
        self.site = self.bench / "sites" / "dev.local"
        self.site.mkdir(parents=True)
        (self.site / "site_config.json").write_text(json.dumps({"developer_mode": 1}))
        self.repo = Path(tmp) / "app"
        (self.repo / "myapp").mkdir(parents=True)
        (self.repo / "myapp" / "hooks.py").write_text("")
        self.values = {**VALUES, "BENCH_PATH": str(self.bench)}


class DoctorChecksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = Ctx(self.tmp.name)

    def check(self, fn, outputs=None):
        with mock.patch.object(doctor, "run", fake_run(outputs or {})):
            return fn(self.ctx.values, self.ctx.repo)

    def test_node_passes_on_the_wanted_major_and_fails_on_node_22(self):
        self.assertEqual(self.check(doctor.check_node, {"node": "v14.21.3"}), [])
        bad = self.check(doctor.check_node, {"node": "v22.1.0"})
        self.assertEqual(len(bad), 1)
        self.assertIn("22.1.0", bad[0])

    def test_node_missing_fails(self):
        self.assertEqual(len(self.check(doctor.check_node)), 1)

    def test_developer_mode_off_fails(self):
        self.assertEqual(self.check(doctor.check_developer_mode), [])
        (self.ctx.site / "site_config.json").write_text(json.dumps({"developer_mode": 0}))
        self.assertEqual(len(self.check(doctor.check_developer_mode)), 1)
        (self.ctx.site / "site_config.json").write_text("{}")
        self.assertEqual(len(self.check(doctor.check_developer_mode)), 1)

    def test_app_installed(self):
        self.assertEqual(self.check(doctor.check_app_installed, {"list-apps": "frappe\nmyapp 1.0"}), [])
        self.assertEqual(len(self.check(doctor.check_app_installed, {"list-apps": "frappe\nerpnext"})), 1)

    def test_core_apps_on_the_major_branch_and_clean(self):
        for name in ("frappe", "erpnext"):
            (self.ctx.bench / "apps" / name).mkdir(parents=True)
        ok = {"--show-current": "version-13", "status": ""}
        self.assertEqual(self.check(doctor.check_core_apps, ok), [])
        wrong = self.check(doctor.check_core_apps, {"--show-current": "develop", "status": ""})
        self.assertEqual(len(wrong), 2)
        dirty = self.check(doctor.check_core_apps, {"--show-current": "version-13", "status": " M a.py"})
        self.assertEqual(len(dirty), 2)

    def test_services_use_bench_doctor(self):
        self.assertEqual(self.check(doctor.check_services, {"doctor": "ok"}), [])
        self.assertEqual(len(self.check(doctor.check_services)), 1)

    def test_pending_patch_fails(self):
        (self.ctx.repo / "myapp" / "patches.txt").write_text(
            "[pre_model_sync]\nmyapp.patches.a  # note\n\n# comment\nexecute:frappe.db.commit()\n"
        )
        done = "patch\nmyapp.patches.a\nexecute:frappe.db.commit()\n"
        self.assertEqual(self.check(doctor.check_patches, {"mariadb": done}), [])
        pending = self.check(doctor.check_patches, {"mariadb": "patch\nmyapp.patches.a\n"})
        self.assertEqual(len(pending), 1)
        self.assertIn("execute:frappe.db.commit()", pending[0])

    def test_no_patches_file_passes(self):
        self.assertEqual(self.check(doctor.check_patches), [])

    def test_git_identity(self):
        both = {"user.name": "t", "user.email": "t@example.com"}
        self.assertEqual(self.check(doctor.check_git_identity, both), [])
        self.assertEqual(len(self.check(doctor.check_git_identity, {"user.name": "t"})), 1)

    def test_pre_commit_needs_the_tool_and_both_hooks(self):
        import subprocess

        subprocess.run(["git", "init", "-q", str(self.ctx.repo)], check=True)
        with mock.patch.object(doctor.shutil, "which", return_value=None):
            self.assertEqual(len(doctor.check_pre_commit(self.ctx.values, self.ctx.repo)), 1)
        with mock.patch.object(doctor.shutil, "which", return_value="/bin/pre-commit"):
            self.assertEqual(len(doctor.check_pre_commit(self.ctx.values, self.ctx.repo)), 1)
            hooks = self.ctx.repo / ".git" / "hooks"
            for name in ("pre-commit", "commit-msg"):
                (hooks / name).write_text("#!/bin/sh\n")
            self.assertEqual(doctor.check_pre_commit(self.ctx.values, self.ctx.repo), [])


class DoctorRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = Ctx(self.tmp.name)
        self.git_dir = Path(self.tmp.name) / "gitdir"
        self.git_dir.mkdir()

    def run_all(self, checks):
        with mock.patch.object(doctor, "CHECKS", checks), mock.patch.object(
            doctor, "git_dir", return_value=self.git_dir
        ):
            return doctor.report(self.ctx.values, self.ctx.repo)

    def test_all_ok_writes_the_stamp_and_summary(self):
        lines, ok = self.run_all([("a", lambda v, r: [], "fix a"), ("b", lambda v, r: [], "fix b")])
        self.assertTrue(ok)
        self.assertTrue(lines[-1].startswith("ai-coding-doctor v1: 2/2 OK on dev.local ("))
        self.assertEqual(lines[0], "✔ a")
        stamp = json.loads((self.git_dir / "ai-coding-doctor.json").read_text())
        self.assertEqual(stamp["site"], "dev.local")
        self.assertEqual(stamp["result"], "ok")
        self.assertEqual(stamp["version"], 1)

    def test_a_failure_shows_problem_and_hint_and_writes_no_stamp(self):
        lines, ok = self.run_all([("a", lambda v, r: [], "fix a"), ("b", lambda v, r: ["bad"], "fix b")])
        self.assertFalse(ok)
        self.assertIn("✘ b: bad", lines)
        self.assertIn("  fix: fix b", lines)
        self.assertTrue(lines[-1].startswith("ai-coding-doctor v1: 1/2 OK"))
        self.assertFalse((self.git_dir / "ai-coding-doctor.json").exists())

    def test_main_exits_1_when_a_check_fails(self):
        with mock.patch.object(doctor, "load_values", return_value=self.ctx.values), mock.patch.object(
            doctor, "report", return_value=(["✘ x: bad"], False)
        ):
            self.assertEqual(doctor.main([str(self.ctx.repo)]), 1)


if __name__ == "__main__":
    unittest.main()
