import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "branch-check.py"
FAKE_GH = """#!/usr/bin/env python3
import os
import sys
args = sys.argv[1:]
if args[:1] == ["extension"]:
	print(open("EXT_FILE").read() if os.path.exists("EXT_FILE") else "")
	sys.exit(0)
branch = args[args.index("--head") + 1]
path = "PRS_DIR/" + branch.replace("/", "_")
import os
print(open(path).read() if os.path.exists(path) else "[]")
"""


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class BranchCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        self.origin = base / "origin.git"
        git(base, "init", "-q", "--bare", str(self.origin))
        git(self.repo, "remote", "add", "origin", str(self.origin))
        (self.repo / "a.txt").write_text("a\n")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-q", "-m", "init")
        self.prs = base / "prs"
        self.prs.mkdir()
        self.gh = base / "gh"
        self.ext = base / "ext"
        self.gh.write_text(FAKE_GH.replace("PRS_DIR", str(self.prs)).replace("EXT_FILE", str(self.ext)))
        self.gh.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def branch(self, name):
        git(self.repo, "branch", name)
        return git(self.repo, "rev-parse", name)

    def set_prs(self, name, prs):
        (self.prs / name.replace("/", "_")).write_text(json.dumps(prs))

    def run_check(self):
        env = dict(os.environ, WORKTREE_CHECK_GH=str(self.gh), GH_REPO="owner/demo")
        return subprocess.run(
            [sys.executable, str(SCRIPT)], cwd=self.repo, capture_output=True, text=True, env=env
        )

    def test_no_other_branch_is_clean(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("no old branches", result.stdout)

    def test_merged_branch_gets_cleanup_commands(self):
        head = self.branch("feat/1-x")
        self.set_prs("feat/1-x", [{"number": 7, "state": "MERGED", "headRefOid": head}])
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("git branch -D feat/1-x", result.stdout)
        self.assertIn("git pull", result.stdout)

    def test_open_pr_is_listed_but_does_not_block(self):
        head = self.branch("feat/2-y")
        self.set_prs("feat/2-y", [{"number": 8, "state": "OPEN", "headRefOid": head}])
        result = self.run_check()
        self.assertEqual(result.returncode, 0)
        self.assertIn("#8 is open", result.stdout)
        self.assertNotIn("git branch -D", result.stdout)

    def commit_on(self, name, filename):
        """Add one commit on a branch that is not checked out, with a worktree-free trick."""
        git(self.repo, "checkout", "-q", name)
        (self.repo / filename).write_text("x\n")
        git(self.repo, "add", filename)
        git(self.repo, "commit", "-q", "-m", "work on " + name)
        git(self.repo, "checkout", "-q", "main")

    def test_branch_without_pr_gets_push_command(self):
        self.branch("feat/3-z")
        self.commit_on("feat/3-z", "z.txt")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("no pull request", result.stdout)
        self.assertIn("git push -u origin feat/3-z", result.stdout)

    def test_closed_unmerged_pr_is_not_deleted(self):
        head = self.branch("feat/4-w")
        self.set_prs("feat/4-w", [{"number": 9, "state": "CLOSED", "headRefOid": head}])
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("closed without a merge", result.stdout)
        self.assertNotIn("git branch -D", result.stdout)

    def test_commits_after_merge_are_not_deleted(self):
        self.branch("feat/5-v")
        self.commit_on("feat/5-v", "v.txt")
        self.set_prs("feat/5-v", [{"number": 10, "state": "MERGED", "headRefOid": "0" * 40}])
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("after the merge", result.stdout)
        self.assertNotIn("git branch -D", result.stdout)

    def test_unmerged_commits_are_listed_with_the_pr_command(self):
        self.branch("feat/12-q")
        self.commit_on("feat/12-q", "q.txt")
        result = self.run_check()
        self.assertIn("work on feat/12-q", result.stdout)
        self.assertIn("gh pr create --draft --head feat/12-q", result.stdout)
        self.assertNotIn("git branch -D", result.stdout)

    def test_empty_branch_without_pr_gets_a_delete_command(self):
        self.branch("worktree-demo")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("no commits of its own", result.stdout)
        self.assertIn("git branch -D worktree-demo", result.stdout)
        self.assertNotIn("gh pr create", result.stdout)

    def test_merged_branch_in_a_worktree_gets_worktree_commands(self):
        head = self.branch("feat/6-u")
        self.set_prs("feat/6-u", [{"number": 11, "state": "MERGED", "headRefOid": head}])
        wt = Path(self.tmp.name) / "wt"
        git(self.repo, "worktree", "add", "-q", str(wt), "feat/6-u")
        result = self.run_check()
        self.assertIn(f"python3 scripts/worktree-check.py {wt}", result.stdout)
        self.assertIn(f"git worktree remove {wt}", result.stdout)
        check, end, remove = (
            result.stdout.index(s)
            for s in (f"worktree-check.py {wt}", "end the Claude session", f"git worktree remove {wt}")
        )
        self.assertLess(check, end)
        self.assertLess(end, remove)

    def test_remote_branch_gets_a_delete_command(self):
        head = self.branch("feat/7-r")
        git(self.repo, "push", "-q", "origin", "feat/7-r")
        self.set_prs("feat/7-r", [{"number": 12, "state": "MERGED", "headRefOid": head}])
        self.assertIn("git push origin --delete feat/7-r", self.run_check().stdout)

    def test_stale_remote_ref_gets_no_delete_command(self):
        head = self.branch("feat/8-s")
        git(
            self.repo, "update-ref", "refs/remotes/origin/feat/8-s", head
        )  # stale: the remote has no such branch
        self.set_prs("feat/8-s", [{"number": 13, "state": "MERGED", "headRefOid": head}])
        result = self.run_check()
        self.assertNotIn("--delete", result.stdout)
        self.assertIn("git fetch --prune", result.stdout)

    def test_remote_only_merged_branch_gets_a_delete_command(self):
        head = self.branch("feat/10-o")
        git(self.repo, "push", "-q", "origin", "feat/10-o")
        git(self.repo, "branch", "-q", "-D", "feat/10-o")
        self.set_prs("feat/10-o", [{"number": 15, "state": "MERGED", "headRefOid": head}])
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("git push origin --delete feat/10-o", result.stdout)

    def test_remote_only_open_branch_is_left_alone(self):
        head = self.branch("feat/11-p")
        git(self.repo, "push", "-q", "origin", "feat/11-p")
        git(self.repo, "branch", "-q", "-D", "feat/11-p")
        self.set_prs("feat/11-p", [{"number": 16, "state": "OPEN", "headRefOid": head}])
        self.assertEqual(self.run_check().returncode, 0)

    def test_merged_branch_points_to_gh_poi(self):
        head = self.branch("feat/9-m")
        self.set_prs("feat/9-m", [{"number": 14, "state": "MERGED", "headRefOid": head}])
        self.assertIn("gh poi", self.run_check().stdout)

    def install_poi(self):
        self.ext.write_text("gh poi\tseachicken/gh-poi\tv0.18.0\n")

    def test_with_gh_poi_a_merged_branch_gets_no_per_branch_delete(self):
        head = self.branch("feat/6-u")
        self.set_prs("feat/6-u", [{"number": 11, "state": "MERGED", "headRefOid": head}])
        wt = Path(self.tmp.name) / "wt"
        git(self.repo, "worktree", "add", "-q", str(wt), "feat/6-u")
        self.install_poi()
        out = self.run_check().stdout
        self.assertNotIn("git worktree remove", out)
        self.assertNotIn("git branch -D", out)
        self.assertLess(out.index("end the Claude session"), out.index("the user runs: gh poi"))

    def test_with_gh_poi_an_empty_branch_keeps_its_delete_command(self):
        self.branch("worktree-demo")
        self.install_poi()
        self.assertIn("git branch -D worktree-demo", self.run_check().stdout)

    def park(self, parked):
        (self.repo / "ai-coding.json").write_text(
            json.dumps({"base_branch": "main", "parked_branches": parked})
        )

    def test_parked_branch_with_commits_does_not_block(self):
        self.branch("docs/roadmap")
        self.commit_on("docs/roadmap", "r.txt")
        self.park({"docs/roadmap": "epic #304: keep out of main"})
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("docs/roadmap: parked (epic #304: keep out of main)", result.stdout)
        self.assertNotIn("gh pr create", result.stdout)

    def test_parked_branch_does_not_hide_a_stuck_branch(self):
        self.branch("docs/roadmap")
        self.commit_on("docs/roadmap", "r.txt")
        self.branch("feat/14-n")
        self.commit_on("feat/14-n", "n.txt")
        self.park({"docs/roadmap": "later"})
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("parked (later)", result.stdout)
        self.assertIn("gh pr create --draft --head feat/14-n", result.stdout)

    def test_gone_parked_branch_gets_a_warning(self):
        self.park({"docs/old": "done"})
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("parked branch docs/old is gone", result.stdout)

    def test_missing_gh_poi_gets_the_install_command(self):
        head = self.branch("feat/9-m")
        self.set_prs("feat/9-m", [{"number": 14, "state": "MERGED", "headRefOid": head}])
        self.assertIn("gh extension install seachicken/gh-poi", self.run_check().stdout)

    def test_installed_gh_poi_gets_no_install_command(self):
        head = self.branch("feat/9-m")
        self.set_prs("feat/9-m", [{"number": 14, "state": "MERGED", "headRefOid": head}])
        self.install_poi()
        self.assertNotIn("extension install", self.run_check().stdout)

    def test_squash_merged_commits_before_the_merge_are_not_listed(self):
        self.branch("feat/13-p")
        self.commit_on("feat/13-p", "p1.txt")
        merged_head = git(self.repo, "rev-parse", "feat/13-p")
        self.commit_on("feat/13-p", "p2.txt")
        self.set_prs("feat/13-p", [{"number": 17, "state": "MERGED", "headRefOid": merged_head}])
        out = self.run_check().stdout
        self.assertIn("work on feat/13-p", out)
        self.assertEqual(out.count("# not in the base branch"), 1)
