#!/usr/bin/env python3
"""Check that .env matches the real environment, before the first code change.

The rule is in rules/env-check.md. The variables are in standards/env.md.

Usage:
    check-env.py [repo path] [--no-issues]

Prints one line per failure and exits 1. Prints nothing and exits 0 when
every value matches. It also names the open issues without a priority label,
on stderr: a note, not a failure. --no-issues skips that gh call. Set
CHECK_ENV_GH to use another gh binary (for tests). Python 3.8, no third-party
dependencies.
"""

import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import env  # noqa: E402
import gitignore  # noqa: E402
import hacheck  # noqa: E402
import remotes  # noqa: E402

REQUIRED = [
    "BENCH_PATH",
    "SITE",
    "FRAPPE_MAJOR",
    "PYTHON_VERSION",
    "NODE_VERSION",
    "GH_REPO",
    "GIT_REMOTE",
    "BASE_BRANCH",
]
TYPES = ("frappe-app", "tooling", "home-assistant")
ISSUE_BRANCH = re.compile(
    r"^(build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test)/\d+-[a-z0-9][a-z0-9-]*$"
)
KEY = re.compile(r"^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=", re.M)


def run(args, cwd=None):
    """Output of a command, or None when it fails."""
    try:
        result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def bench_of(values):
    return Path(os.path.expanduser(values["BENCH_PATH"]))


def check_bench_path(values, repo):
    if not (bench_of(values) / "apps" / "frappe").is_dir():
        return ["BENCH_PATH: %s has no apps/frappe" % values["BENCH_PATH"]]
    return []


def check_site(values, repo):
    if not (bench_of(values) / "sites" / values["SITE"]).is_dir():
        return ["SITE: %s is not in %s/sites" % (values["SITE"], values["BENCH_PATH"])]
    return []


def check_frappe_major(values, repo):
    init = bench_of(values) / "apps" / "frappe" / "frappe" / "__init__.py"
    found = re.search(r'^__version__\s*=\s*["\'](\d+)', init.read_text(), re.M) if init.is_file() else None
    if not found:
        return ["FRAPPE_MAJOR: cannot read frappe.__version__ in the bench"]
    if found.group(1) != values["FRAPPE_MAJOR"]:
        return [
            "FRAPPE_MAJOR: .env says %s, the bench has frappe %s" % (values["FRAPPE_MAJOR"], found.group(1))
        ]
    return []


def same_prefix(wanted, actual):
    """True when actual is wanted or starts with wanted at a dot: 3.8 matches 3.8.10."""
    return actual == wanted or actual.startswith(wanted + ".")


def check_python_version(values, repo):
    out = run([str(bench_of(values) / "env" / "bin" / "python"), "--version"])
    found = re.search(r"Python (\d+\.\d+(?:\.\d+)?)", out or "")
    if not found:
        return ["PYTHON_VERSION: cannot run %s/env/bin/python --version" % values["BENCH_PATH"]]
    if not same_prefix(values["PYTHON_VERSION"], found.group(1)):
        return [
            "PYTHON_VERSION: .env says %s, the bench python is %s"
            % (values["PYTHON_VERSION"], found.group(1))
        ]
    return []


def check_node_version(values, repo):
    nvmrc = Path(repo) / ".nvmrc"
    if not nvmrc.is_file():
        return ["NODE_VERSION: .nvmrc not found in the repo"]
    wanted = nvmrc.read_text().strip().lstrip("v")
    given = values["NODE_VERSION"].lstrip("v")
    if not (same_prefix(given, wanted) or same_prefix(wanted, given)):
        return ["NODE_VERSION: .env says %s, .nvmrc says %s" % (values["NODE_VERSION"], wanted)]
    return []


def check_git_remote(values, repo):
    if run(["git", "remote", "get-url", values["GIT_REMOTE"]], repo) is None:
        return ["GIT_REMOTE: no remote named %s" % values["GIT_REMOTE"]]
    return []


def check_extra_remotes(manifest, repo):
    """Only GIT_REMOTE and the remotes of allowed_remotes. An allowed one is read-only over HTTPS."""
    names = (run(["git", "remote"], repo) or "").split()
    values = env.load(repo)
    base = manifest["base_branch"]
    main = values.get("GIT_REMOTE") or remotes.remote_of(repo, base, base)
    allowed = manifest.get("allowed_remotes") or {}
    lines = []
    for name in names:
        if name == main:
            continue
        if name not in allowed:
            lines.append(
                "remote %s: not expected. Ask the user if it is needed: remove it, or list it in "
                "allowed_remotes of ai-coding.json (standards/env.md)" % name
            )
            continue
        if not (run(["git", "remote", "get-url", name], repo) or "").startswith("https://"):
            lines.append("remote %s: an allowed remote uses an HTTPS URL" % name)
        if run(["git", "remote", "get-url", "--push", name], repo) != "DISABLED":
            lines.append(
                "remote %s: disable its push URL: git remote set-url --push %s DISABLED" % (name, name)
            )
    return lines


def check_gh_repo(values, repo):
    url = run(["git", "remote", "get-url", values["GIT_REMOTE"]], repo)
    if url is None:
        return []  # check_git_remote reports it
    found = re.search(r"github\.com[:/](.+?)(?:\.git)?/?$", url)
    if not found or found.group(1).lower() != values["GH_REPO"].lower():
        return ["GH_REPO: .env says %s, remote %s is %s" % (values["GH_REPO"], values["GIT_REMOTE"], url)]
    return []


def check_base_branch(values, repo):
    ref = "refs/remotes/%s/%s" % (values["GIT_REMOTE"], values["BASE_BRANCH"])
    if run(["git", "rev-parse", "--verify", "-q", ref], repo) is None:
        return ["BASE_BRANCH: %s/%s does not exist" % (values["GIT_REMOTE"], values["BASE_BRANCH"])]
    if run(["git", "merge-base", "--is-ancestor", ref, "HEAD"], repo) is None:
        return ["BASE_BRANCH: HEAD does not contain %s/%s" % (values["GIT_REMOTE"], values["BASE_BRANCH"])]
    return []


CHECKS = [
    check_site,
    check_frappe_major,
    check_python_version,
    check_node_version,
    check_git_remote,
    check_gh_repo,
    check_base_branch,
]
# A wrong BENCH_PATH is reported once. The checks that read the bench are skipped.
CHECKS_WITHOUT_BENCH = [check_node_version, check_git_remote, check_gh_repo, check_base_branch]


def read_manifest(repo):
    """(manifest dict, None), or (None, one failure line). Validates the fields for the repo type."""
    path = Path(repo) / "ai-coding.json"
    setup = "run python3 %s/scripts/env-sync.py %s --init (docs/developer/env-check.md)" % (ROOT, repo)
    if not path.is_file():
        return None, "ai-coding.json not found: " + setup
    try:
        manifest = json.loads(path.read_text())
    except ValueError as error:
        return None, "ai-coding.json is not valid JSON: %s" % error
    kind = manifest.get("type")
    if kind not in TYPES:
        return None, "ai-coding.json: type must be one of %s" % ", ".join(TYPES)
    if not isinstance(manifest.get("base_branch"), str) or not manifest["base_branch"]:
        return None, "ai-coding.json: base_branch is missing"
    protected = manifest.get("protected_branches")
    if not isinstance(protected, list) or not protected:
        return None, "ai-coding.json: protected_branches must list at least the base branch"
    if "indent" in manifest and manifest["indent"] not in ("tab", "space", "per-file"):
        return None, "ai-coding.json: indent must be tab, space or per-file (docs/specs/indent-style.md)"
    requirements = manifest.get("requirements")
    if kind == "frappe-app" and not (
        isinstance(requirements, dict) and requirements.get("prod") and requirements.get("dev")
    ):
        return (
            None,
            "ai-coding.json: requirements needs a prod file and a dev file, for example requirements.txt and requirements-dev.txt",
        )
    return manifest, None


def branch_of(repo):
    return run(["git", "symbolic-ref", "--short", "-q", "HEAD"], repo) or ""


def check_branch(manifest, repo, allow_detached=False):
    """Work happens on a short-lived branch named <type>/<issue#>-<slug>, never on a protected branch.

    allow_detached: the prompt hook passes it, so a read-only prompt in a new job passes. The edit gate does not."""
    branch = branch_of(repo)
    if allow_detached and not branch:
        return []
    if any(fnmatch.fnmatch(branch, pattern) for pattern in manifest["protected_branches"]):
        return [
            "branch %s is protected: make a gh issue, then branch <type>/<issue#>-<slug> from %s"
            % (branch, manifest["base_branch"])
        ]
    if not ISSUE_BRANCH.match(branch):
        return [
            "branch %s has no issue number: make a gh issue first, then branch <type>/<issue#>-<slug> (standards/GIT-STANDARDS.md)"
            % (branch or "(detached HEAD)")
        ]
    return []


def check_pre_commit(manifest, repo):
    if not (Path(repo) / ".pre-commit-config.yaml").is_file():
        return [".pre-commit-config.yaml not found: add the lint config (standards/frappe/base)"]
    path = run(["git", "rev-parse", "--git-path", "hooks/pre-commit"], repo)
    if path is None or not (Path(repo) / path).exists():
        if run(["git", "config", "--get", "core.hooksPath"], repo):
            return [
                "pre-commit hook is not installed: core.hooksPath is set, so pre-commit install refuses to run. Run git config --local --unset-all core.hooksPath, then pre-commit install"
            ]
        return ["pre-commit hook is not installed: run pre-commit install"]
    return []


def check_commitlint(manifest, repo):
    """The commitlint hook must run: a hook that crashes blocks every commit."""
    config = Path(repo) / ".pre-commit-config.yaml"
    if not config.is_file() or "id: commitlint" not in config.read_text():
        return []
    # The hook reads <git dir>/COMMIT_EDITMSG and ignores --commit-msg-filename.
    git_dir = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True
    ).stdout.strip()
    message = Path(git_dir) / "COMMIT_EDITMSG"
    saved = message.read_text() if message.is_file() else None
    message.write_text("feat: env check (#1)\n")
    try:
        result = subprocess.run(
            [
                "pre-commit",
                "run",
                "commitlint",
                "--hook-stage",
                "commit-msg",
                "--commit-msg-filename",
                str(message),
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return ["commitlint: cannot run the hook (%s): fix node and pre-commit" % error]
    finally:
        if saved is None:
            message.unlink(missing_ok=True)
        else:
            message.write_text(saved)
    if result.returncode == 0:
        return []
    lines = [l.strip() for l in (result.stdout + result.stderr).splitlines() if "error" in l.lower()]
    detail = lines[0] if lines else "exit %d" % result.returncode
    return [
        "commitlint: the hook fails on a valid message (%s). Fix it, then run pre-commit clean (docs/developer/env-check.md)"
        % detail
    ]


def check_linters(manifest, repo):
    """The linter hooks that standards/linters.json names must install: a hook that cannot run lets bad files through."""
    config = Path(repo) / ".pre-commit-config.yaml"
    if not config.is_file():
        return []
    text = config.read_text()
    known = json.loads((ROOT / "standards" / "linters.json").read_text())["extensions"]
    ids = {hook for hooks in known.values() for hook in hooks if hook != "builtin"}
    if not any(re.search(r"\bid:\s*%s\s*$" % re.escape(hook), text, re.M) for hook in ids):
        return []
    try:
        result = subprocess.run(
            ["pre-commit", "install-hooks"], cwd=repo, capture_output=True, text=True, timeout=120
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return ["linters: cannot run pre-commit install-hooks (%s): fix pre-commit, then run it" % error]
    if result.returncode == 0:
        return []
    lines = [l.strip() for l in (result.stdout + result.stderr).splitlines() if l.strip()]
    detail = next(
        (l for l in lines if "error" in l.lower()), lines[0] if lines else "exit %d" % result.returncode
    )
    return [
        "linters: pre-commit install-hooks fails (%s). Fix .pre-commit-config.yaml or the network, then run pre-commit install-hooks"
        % detail
    ]


def check_requirements(manifest, repo):
    lines = []
    for kind in ("prod", "dev"):
        name = manifest["requirements"][kind]
        if not (Path(repo) / name).is_file():
            lines.append("requirements: %s file %s not found" % (kind, name))
    return lines


def check_manifest_base(values, manifest):
    if values["BASE_BRANCH"] != manifest["base_branch"]:
        return [
            "BASE_BRANCH: .env says %s, ai-coding.json says %s"
            % (values["BASE_BRANCH"], manifest["base_branch"])
        ]
    return []


HA_REQUIRED = ["HA_URL", "HA_TOKEN_READ", "GH_REPO", "GIT_REMOTE", "BASE_BRANCH"]
# Named in .env.example, but their value may be empty: the agent starts with the lowest token.
HA_OPTIONAL = ["HA_TOKEN_ADMIN", "HA_BACKUP_KEY", "GDRIVE_"]


def ha_env_failures(repo, manifest):
    """.env of a home-assistant repo: the server, the read token and the git values (#175)."""
    example = repo / ".env.example"
    if not env.env_file(repo):
        return [".env not found: copy .env.example to .env and set the values"]
    if not example.is_file():
        return [
            ".env.example not found: run python3 %s/scripts/env-sync.py %s --init --type home-assistant"
            % (ROOT, repo)
        ]
    named = KEY.findall(example.read_text())
    absent = [
        n.replace("GDRIVE_", "GDRIVE_*") for n in HA_OPTIONAL if not any(k.startswith(n) for k in named)
    ]
    lines = [".env.example: add %s" % ", ".join(absent)] if absent else []
    try:
        values = env.require(repo, HA_REQUIRED)
    except env.EnvError as error:
        return lines + [str(error)]
    lines += check_manifest_base(values, manifest)
    for check in (check_git_remote, check_gh_repo, check_base_branch):
        lines.extend(check(values, repo))
    return lines + hacheck.check(values)


def env_failures(repo, manifest):
    example = repo / ".env.example"
    if not env.env_file(repo):
        return [".env not found: copy .env.example to .env and set the values"]
    if not example.is_file():
        return [".env.example not found: run python3 %s/scripts/env-sync.py %s --init" % (ROOT, repo)]
    names = REQUIRED + [k for k in KEY.findall(example.read_text()) if k not in REQUIRED]
    try:
        values = env.require(repo, names)
    except env.EnvError as error:
        return [str(error)]
    lines = check_bench_path(values, repo) + check_manifest_base(values, manifest)
    for check in CHECKS if not lines else CHECKS_WITHOUT_BENCH:
        lines.extend(check(values, repo))
    return lines


def failures(repo, allow_detached=False):
    repo = Path(repo)
    manifest, error = read_manifest(repo)
    if error:
        return [error]
    lines = (
        check_branch(manifest, repo, allow_detached)
        + check_pre_commit(manifest, repo)
        + check_commitlint(manifest, repo)
        + check_linters(manifest, repo)
        + gitignore.failures(repo)
        + check_extra_remotes(manifest, repo)
    )
    if manifest["type"] == "frappe-app":
        lines += check_requirements(manifest, repo) + env_failures(repo, manifest)
    if manifest["type"] == "home-assistant":
        lines += ha_env_failures(repo, manifest)
    return lines


def unlabelled_issues(repo):
    """Numbers of the open issues without a priority label. Empty when gh cannot tell (offline, no login)."""
    command = [os.environ.get("CHECK_ENV_GH", "gh"), "issue", "list", "--state", "open"]
    command += ["--limit", "500", "--json", "number,labels"]
    try:
        found = json.loads(run(command, repo) or "[]")
    except ValueError:
        return []
    return sorted(
        i["number"] for i in found if not any(l["name"].startswith("priority:") for l in i["labels"])
    )


def main(argv):
    paths = [a for a in argv[1:] if a != "--no-issues"]
    repo = paths[0] if paths else "."
    lines = failures(repo)
    for line in lines:
        print(line)
    if "--no-issues" not in argv and (Path(repo) / "ai-coding.json").is_file():
        numbers = unlabelled_issues(repo)
        if numbers:
            print(
                "note: open issues without a priority label: %s (gh issue edit <n> --add-label priority:P2)"
                % ", ".join("#%d" % n for n in numbers),
                file=sys.stderr,
            )
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
