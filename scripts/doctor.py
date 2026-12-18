#!/usr/bin/env python3
"""Check the local setup of a Frappe app before the first commit.

The design is in docs/specs/frappe-doctor.md.

Usage:
    doctor.py [repo path]

Prints one line per check: a tick, or a cross with the problem and a fix hint.
The last line is `ai-coding-doctor v1: N/N OK on <site> (<date>)`. Exits 1 on any
cross. On success it writes <git dir>/ai-coding-doctor.json. It reads the bench
and the site database and never changes them. Python 3.8, no third-party
dependencies.
"""

import datetime
import importlib.util
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import env  # noqa: E402

_spec = importlib.util.spec_from_file_location("check_env", ROOT / "scripts" / "check-env.py")
check_env = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_env)

VERSION = 1
STAMP = "ai-coding-doctor.json"
CORE_APPS = ("frappe", "erpnext")


def run(args, cwd=None):
    """Output of a command, or None when it fails."""
    return check_env.run(args, cwd)


def bench_of(values):
    return check_env.bench_of(values)


def bench_cmd(values, *args):
    return run([shutil.which("bench") or "bench", "--site", values["SITE"], *args], bench_of(values))


def app_name(repo):
    """The package folder of the app: the first folder with a hooks.py."""
    found = sorted(Path(repo).glob("*/hooks.py"))
    return found[0].parent.name if found else None


def check_node(values, repo):
    found = (run(["node", "--version"]) or "").lstrip("v")
    wanted = values["NODE_VERSION"].lstrip("v")
    if not found:
        return ["node is not installed or not on PATH"]
    if not check_env.same_prefix(wanted, found):
        return ["node is %s, .env wants %s" % (found, wanted)]
    return []


def check_developer_mode(values, repo):
    path = bench_of(values) / "sites" / values["SITE"] / "site_config.json"
    try:
        config = json.loads(path.read_text())
    except (OSError, ValueError):
        return ["cannot read %s" % path]
    if config.get("developer_mode") != 1:
        return ["developer_mode is not 1 in site_config.json"]
    return []


def check_app_installed(values, repo):
    app = app_name(repo)
    if not app:
        return ["no app folder with hooks.py in the repo"]
    out = bench_cmd(values, "list-apps")
    if out is None:
        return ["cannot run bench --site %s list-apps" % values["SITE"]]
    if app not in [line.split()[0] for line in out.splitlines() if line.strip()]:
        return ["%s is not installed on %s" % (app, values["SITE"])]
    return []


def check_core_apps(values, repo):
    wanted = "version-" + values["FRAPPE_MAJOR"]
    lines = []
    for name in CORE_APPS:
        path = bench_of(values) / "apps" / name
        if not path.is_dir():
            continue
        branch = run(["git", "-C", str(path), "branch", "--show-current"])
        if branch != wanted:
            lines.append("%s is on %s, wanted %s" % (name, branch or "an unknown branch", wanted))
        elif run(["git", "-C", str(path), "status", "--porcelain"]) != "":
            lines.append("%s has uncommitted changes" % name)
    return lines


def check_services(values, repo):
    if bench_cmd(values, "doctor") is None:
        return ["bench --site %s doctor fails: database, Redis or workers are not reachable" % values["SITE"]]
    return []


def patch_lines(path):
    """The patch entries of a patches.txt: no blanks, comments or [sections]."""
    entries = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "[")):
            continue
        if not line.startswith("execute:"):
            line = line.split("#")[0].strip()
        entries.append(line)
    return entries


def check_patches(values, repo):
    app = app_name(repo)
    path = Path(repo) / app / "patches.txt" if app else None
    if not path or not path.is_file():
        return []
    out = bench_cmd(values, "mariadb", "-e", "SELECT patch FROM `tabPatch Log`")
    if out is None:
        return ["cannot read tabPatch Log with bench mariadb"]
    done = {line.strip() for line in out.splitlines()[1:]}
    pending = [entry for entry in patch_lines(path) if entry not in done]
    return ["patch not run: %s" % entry for entry in pending]


def git_dir(repo):
    out = run(["git", "rev-parse", "--absolute-git-dir"], repo)
    return Path(out) if out else None


def check_pre_commit(values, repo):
    if not shutil.which("pre-commit"):
        return ["pre-commit is not on PATH"]
    base = git_dir(repo)
    hooks = Path(run(["git", "rev-parse", "--git-path", "hooks"], repo) or "")
    hooks = hooks if hooks.is_absolute() else Path(repo) / hooks
    missing = [name for name in ("pre-commit", "commit-msg") if not (hooks / name).exists()]
    if base is None or missing:
        return ["git hook not installed: %s" % ", ".join(missing or ["no git dir"])]
    return []


def check_git_identity(values, repo):
    return [
        "git %s is not set" % key
        for key in ("user.name", "user.email")
        if not run(["git", "config", key], repo)
    ]


# (label, check, fix hint). A check returns a list of problems, empty when it passes.
CHECKS = [
    ("bench path", lambda v, r: check_env.check_bench_path(v, r), "set BENCH_PATH in .env"),
    ("site", lambda v, r: check_env.check_site(v, r), "set SITE in .env to a folder of sites/"),
    (
        "frappe major",
        lambda v, r: check_env.check_frappe_major(v, r),
        "set FRAPPE_MAJOR in .env to the bench version",
    ),
    ("python", lambda v, r: check_env.check_python_version(v, r), "fix PYTHON_VERSION or the bench env"),
    ("node", check_node, "nvm use <NODE_VERSION>"),
    ("developer mode", check_developer_mode, "bench --site <site> set-config developer_mode 1"),
    ("app installed", check_app_installed, "bench --site <site> install-app <app>"),
    ("core apps", check_core_apps, "git -C <app> switch version-<major>, then commit or stash changes"),
    ("services", check_services, "bench start, then bench --site <site> enable-scheduler"),
    ("patches", check_patches, "bench --site <site> migrate (the user runs it)"),
    ("git remote", lambda v, r: check_env.check_git_remote(v, r), "git remote add <GIT_REMOTE> <url>"),
    ("gh repo", lambda v, r: check_env.check_gh_repo(v, r), "point GIT_REMOTE at GH_REPO"),
    ("base branch", lambda v, r: check_env.check_base_branch(v, r), "git fetch, then merge the base branch"),
    ("pre-commit", check_pre_commit, "pre-commit install"),
    ("git identity", check_git_identity, "git config user.name <name>; git config user.email <email>"),
]


def report(values, repo):
    """(output lines, True when every check passed). Writes the stamp on success."""
    lines = []
    passed = 0
    for label, check, hint in CHECKS:
        problems = check(values, repo)
        if problems:
            lines.append("✘ %s: %s" % (label, "; ".join(problems)))
            lines.append("  fix: " + hint)
        else:
            passed += 1
            lines.append("✔ " + label)
    today = datetime.date.today().isoformat()
    lines.append(
        "ai-coding-doctor v%d: %d/%d OK on %s (%s)" % (VERSION, passed, len(CHECKS), values["SITE"], today)
    )
    ok = passed == len(CHECKS)
    if ok:
        base = git_dir(repo)
        if base:
            stamp = {"version": VERSION, "date": today, "site": values["SITE"], "result": "ok"}
            (base / STAMP).write_text(json.dumps(stamp) + "\n")
    return lines, ok


def load_values(repo):
    return env.require(repo, check_env.REQUIRED)


def main(argv):
    repo = Path(argv[0] if argv else ".").resolve()
    try:
        values = load_values(repo)
    except env.EnvError as error:
        print("error: %s" % error)
        return 1
    lines, ok = report(values, repo)
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
