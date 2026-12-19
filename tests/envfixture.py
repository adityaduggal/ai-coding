"""A fake frappe app repo and bench, shared by the env check tests."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts" / "lib"))
import gitignore  # noqa: E402

VALUES = {
    "SITE": "dev.local",
    "FRAPPE_MAJOR": "13",
    "PYTHON_VERSION": "3.8",
    "NODE_VERSION": "14.21",
    "GH_REPO": "owner/app",
    "GIT_REMOTE": "upstream",
    "BASE_BRANCH": "version-13",
}
MANIFEST = {
    "type": "frappe-app",
    "base_branch": "version-13",
    "protected_branches": ["version-13", "version-13-hotfix"],
    "requirements": {"prod": "requirements.txt", "dev": "requirements-dev.txt"},
}


def write_gitignore(repo, kind=None):
    (Path(repo) / ".gitignore").write_text(gitignore.block(kind))


def pre_commit_config(*ids):
    """A .pre-commit-config.yaml that the real pre-commit accepts and installs offline."""
    return "repos:\n  - repo: local\n    hooks:\n" + "".join(
        "      - id: %s\n        name: %s\n        entry: 'true'\n        language: system\n" % (i, i)
        for i in ids
    )


PRE_COMMIT = pre_commit_config("ruff", "eslint", "prettier", "check-json")


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def build(base):
    """Create base/bench and base/app. Returns (bench, repo). The repo is on branch feat/1-x."""
    base = Path(base)
    bench = base / "bench"
    (bench / "apps" / "frappe" / "frappe").mkdir(parents=True)
    (bench / "apps" / "frappe" / "frappe" / "__init__.py").write_text('__version__ = "13.50.1"\n')
    (bench / "sites" / "dev.local").mkdir(parents=True)
    (bench / "env" / "bin").mkdir(parents=True)
    python = bench / "env" / "bin" / "python"
    python.write_text('#!/bin/sh\necho "Python 3.8.10"\n')
    python.chmod(0o755)
    repo = base / "app"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "hooks.py").write_text("")
    for args in (
        ("init", "-q"),
        ("config", "user.email", "t@example.com"),
        ("config", "user.name", "t"),
        ("remote", "add", "upstream", "git@github.com:owner/app.git"),
    ):
        git(repo, *args)
    (repo / ".nvmrc").write_text("v14.21.3\n")
    (repo / ".env.example").write_text("".join("%s=x\n" % k for k in ["BENCH_PATH", *VALUES]))
    (repo / "ai-coding.json").write_text(json.dumps(MANIFEST))
    write_gitignore(repo)
    (repo / ".pre-commit-config.yaml").write_text(PRE_COMMIT)
    (repo / "requirements.txt").write_text("frappe\n")
    (repo / "requirements-dev.txt").write_text("ruff\n")
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\n# pre-commit\n")
    hook.chmod(0o755)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "init")
    git(repo, "update-ref", "refs/remotes/upstream/version-13", "HEAD")
    git(repo, "checkout", "-q", "-b", "feat/1-x")
    write_env(repo, bench)
    return bench, repo


def write_env(repo, bench, **overrides):
    values = {"BENCH_PATH": str(bench), **VALUES, **overrides}
    (Path(repo) / ".env").write_text("".join("%s=%s\n" % item for item in values.items()))
