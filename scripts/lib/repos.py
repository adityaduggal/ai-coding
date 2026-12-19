"""Read standards/repos.json and find where each repo is on this machine.

The paths in repos.json start with ~ and do not fit every machine. A git-ignored
standards/repos.local.json overrides them:

    {"code_root": "D:/coding", "paths": {"haos-control": "D:/coding/haos-control"}}

- paths: the folder of one repo, by name. It wins.
- code_root: a folder that holds repos by name. Used when the path of repos.json
  does not exist, as code_root/<name>.

The file is looked up next to repos.json, and in the main checkout of ai-coding
when a worktree runs the script, because a git-ignored file is not in a worktree
(not when SYNC_REPOS_CONFIG selects another repos.json).
CODE_ROOT in the environment sets code_root. SYNC_REPOS_CONFIG selects another repos.json.
"""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def config_file():
    return Path(os.environ.get("SYNC_REPOS_CONFIG") or ROOT / "standards" / "repos.json")


def main_checkout():
    """The main checkout of ai-coding, also when ROOT is a linked worktree."""
    try:
        common = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--git-common-dir"], capture_output=True, text=True
        ).stdout.strip()
    except OSError:
        return ROOT
    return (ROOT / common).resolve().parent if common else ROOT


def local_overrides(config):
    folders = [config.parent] + (
        [] if os.environ.get("SYNC_REPOS_CONFIG") else [main_checkout() / "standards"]
    )
    for folder in folders:
        path = folder / "repos.local.json"
        if path.is_file():
            try:
                return json.loads(path.read_text())
            except ValueError:
                return {}
    return {}


def load():
    """The repos of repos.json, each with 'path' resolved to a Path for this machine."""
    config = config_file()
    local = local_overrides(config)
    code_root = os.environ.get("CODE_ROOT") or local.get("code_root")
    repos = []
    for repo in json.loads(config.read_text())["repos"]:
        path = Path(os.path.expanduser(local.get("paths", {}).get(repo["name"]) or repo["path"]))
        if code_root and repo["name"] not in local.get("paths", {}) and not path.exists():
            path = Path(os.path.expanduser(code_root)) / repo["name"]
        repos.append({**repo, "path": path})
    return repos
