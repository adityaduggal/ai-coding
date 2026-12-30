#!/usr/bin/env python3
"""Set up a repo so that check-env.py passes. Each step is skipped when it is done.

Usage:
    setup-repo.py <repo> [--site SITE] [--type tooling|home-assistant]

Steps, in order (issue #118):
    1. ai-coding.json, .env.example and .nvmrc      env-sync.py --init
    2. .env                                         env-sync.py
    3. requirements-dev.txt                         an empty file with a comment
    4. lint config and commitlint.config.js         copied from standards/frappe/base and ai-coding;
       ruff rules go to pyproject.toml when it has no [tool.ruff;
       .github/workflows/pre-commit.yml calls the shared check, pinned to an ai-coding commit
    5. nvm install of the .nvmrc version, then pre-commit install
    6. Claude settings and skills                   sync-settings.py, sync-skills.py
    7. .gitignore block (standards/gitignore.txt)   sync-gitignore.py
    8. check-env.py                                 its lines are what is left to do

An app needs --site (the site of its bench, for example dev-rigpl-v12). The
branch is not set up here: make a gh issue, then branch <type>/<issue#>-<slug>
(rules/gh-workflow.md). Type tooling (ai-coding) needs steps 1, 5, 7 and 8 only.
Type home-assistant needs steps 1, 2, 5 (pre-commit install only), 6, 7 and 8. Before
step 5 it copies standards/home-assistant/base (.pre-commit-config.yaml, .yamllint),
commitlint.config.js and the callers pre-commit.yml and check-config.yml (issue #178).
A file the repo has is never overwritten.

Prints one line for each step that changed something, then the check-env lines.
Exits 0 when check-env.py is clean, 1 when it is not. Python 3.8, no
third-party dependencies.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import pin  # noqa: E402

BASE = ROOT / "standards" / "frappe" / "base"
CALLER = ROOT / "standards" / "workflows" / "pre-commit-caller.yml"
REUSABLE = ".github/workflows/pre-commit-reusable.yml"
HA_BASE = ROOT / "standards" / "home-assistant" / "base"
HA_CALLER = ROOT / "standards" / "workflows" / "ha-check-config-caller.yml"
HA_REUSABLE = ".github/workflows/ha-check-config-reusable.yml"
HA_LINT_FILES = [HA_BASE / ".pre-commit-config.yaml", HA_BASE / ".yamllint", ROOT / "commitlint.config.js"]
LINT_FILES = [
    BASE / ".pre-commit-config.yaml",
    BASE / ".eslintrc",
    BASE / ".editorconfig",
    ROOT / "commitlint.config.js",
]


def script(name, *args):
    """Run an ai-coding script. Returns (exit code, output lines)."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / name), *map(str, args)], capture_output=True, text=True
    )
    return result.returncode, (result.stdout + result.stderr).strip().splitlines()


def manifest_type(repo):
    try:
        return json.loads((repo / "ai-coding.json").read_text()).get("type")
    except (OSError, ValueError):
        return None


def init_files(repo, kind, site):
    args = [repo, "--init", "--type", kind] + (["--site", site] if site else [])
    needed = {
        "tooling": ["ai-coding.json"],
        "home-assistant": ["ai-coding.json", ".env.example"],
        "frappe-app": ["ai-coding.json", ".env.example", ".nvmrc"],
    }[kind]
    if all((repo / name).exists() for name in needed):
        return []
    return script("env-sync.py", *args)[1]


def write_gitignore(repo):
    return [l for l in script("sync-gitignore.py", repo)[1] if l.startswith(".gitignore:")]


def make_env(repo):
    return script("env-sync.py", repo)[1]


def make_requirements_dev(repo):
    try:
        name = json.loads((repo / "ai-coding.json").read_text())["requirements"]["dev"]
    except (OSError, ValueError, KeyError):
        return []
    path = repo / name
    if path.exists():
        return []
    path.write_text("# development requirements (linters, test tools)\n")
    return ["created %s" % name]


def add_namespace_global(eslintrc, namespace):
    """The app namespace (frappe.provide) is a global: without it eslint reports no-undef (issue #128)."""
    text = eslintrc.read_text()
    eslintrc.write_text(text.replace('"globals": {\n', '"globals": {\n\t\t"%s": true,\n' % namespace, 1))


def write_ruff(repo):
    """Add the base ruff sections and the version overlay to pyproject.toml, unless it has its own."""
    path = repo / "pyproject.toml"
    text = path.read_text() if path.is_file() else ""
    if "[tool.ruff" in text:
        return []
    spec = importlib.util.spec_from_file_location("apply_precommit", ROOT / "scripts" / "apply-precommit.py")
    precommit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(precommit)
    try:
        major = precommit.env.require(repo, ["FRAPPE_MAJOR"])["FRAPPE_MAJOR"]
    except precommit.env.EnvError as error:
        return ["ruff rules not written: %s" % error]
    ruff = precommit.ruff_sections(
        (BASE / "ruff.toml").read_text(), precommit.load_overlay(ROOT, major).get("ruff", {})
    )
    path.write_text(precommit.merge_ruff(text, ruff))
    return ["added [tool.ruff] to pyproject.toml"]


def copy_lint_config(repo):
    lines = []
    for source in LINT_FILES:
        if not (repo / source.name).exists() and source.is_file():
            shutil.copy(source, repo / source.name)
            if source.name == ".eslintrc":
                add_namespace_global(repo / source.name, repo.name.replace("-", "_"))
            lines.append(
                "created %s from %s"
                % (source.name, source.parent.relative_to(ROOT) if source.parent != ROOT else "ai-coding")
            )
    return lines + write_ruff(repo)


def pin_sha(root=ROOT, reusable=REUSABLE):
    """The commit of ai-coding's default branch to pin, or None when it has no reusable workflow yet."""
    return pin.pin_sha(root, reusable)


def write_caller(repo, name, caller, reusable):
    """Write the caller of a shared check, pinned to an ai-coding commit. The check is required in branch protection."""
    path = repo / ".github" / "workflows" / (name + ".yml")
    if path.exists():
        return []
    sha = pin_sha(ROOT, reusable) if reusable != REUSABLE else pin_sha()
    if not sha:
        return [
            "%s workflow not written: no commit of the ai-coding default branch has %s yet. Merge it, run git fetch in ai-coding, then run this script again"
            % (name, reusable)
        ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(caller.read_text().replace("@PIN@", "@" + sha))
    return ["created .github/workflows/%s.yml, pinned to ai-coding %s" % (name, sha[:7])]


def copy_workflow(repo):
    return write_caller(repo, "pre-commit", CALLER, REUSABLE)


def copy_ha_workflows(repo):
    """The pre-commit check and the Home Assistant check_config check (docs/specs/home-assistant-lint-ci.md)."""
    return copy_workflow(repo) + write_caller(repo, "check-config", HA_CALLER, HA_REUSABLE)


def copy_ha_lint(repo):
    """The base lint files of the type. An existing file is never overwritten."""
    lines = []
    for source in HA_LINT_FILES:
        if not (repo / source.name).exists():
            shutil.copy(source, repo / source.name)
            lines.append("created %s from %s" % (source.name, "standards/home-assistant/base"))
    return lines


def install_node(repo):
    """`nvm install` the .nvmrc version. nvm is a shell function, so it runs in bash."""
    nvmrc = repo / ".nvmrc"
    if not nvmrc.is_file():
        return []
    wanted = nvmrc.read_text().strip().lstrip("v")
    nvm = Path(os.environ.get("NVM_DIR") or Path.home() / ".nvm") / "nvm.sh"
    if not nvm.is_file():
        return ["nvm is not installed: install it, then run this script again (node %s)" % wanted]
    shell = lambda command: subprocess.run(
        ["bash", "-c", '. "$1"; ' + command, "bash", str(nvm), wanted], capture_output=True, text=True
    )
    if shell('nvm which "$2"').returncode == 0:
        return []
    result = shell('nvm install "$2"')
    if result.returncode != 0:
        return [
            "nvm install %s failed: %s"
            % (wanted, " ".join((result.stderr or result.stdout).strip().splitlines()[-1:]))
        ]
    return ["installed node %s (.nvmrc)" % wanted]


def install_hooks(repo):
    hook = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--git-path", "hooks/pre-commit"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    if hook and (repo / hook).exists():
        return []
    if not shutil.which("pre-commit"):
        return ["pre-commit is not installed: pip install pre-commit, then run this script again"]
    result = subprocess.run(["pre-commit", "install"], cwd=repo, capture_output=True, text=True)
    return (result.stdout + result.stderr).strip().splitlines()[-1:] or ["pre-commit install"]


def sync_claude(repo):
    lines = []
    for name in ("sync-settings.py", "sync-skills.py"):
        lines += script(name, repo)[1]
    return lines


def main(argv):
    args = [
        a
        for i, a in enumerate(argv[1:], 1)
        if not a.startswith("--") and argv[i - 1] not in ("--site", "--type")
    ]
    if not args:
        print(__doc__.split("Steps")[0].strip())
        return 1
    repo = Path(args[0]).resolve()
    site = argv[argv.index("--site") + 1] if "--site" in argv else None
    kind = argv[argv.index("--type") + 1] if "--type" in argv else (manifest_type(repo) or "frappe-app")
    steps = [(init_files, (repo, kind, site))]
    if kind == "frappe-app":
        steps += [
            (make_env, (repo,)),
            (make_requirements_dev, (repo,)),
            (copy_lint_config, (repo,)),
            (copy_workflow, (repo,)),
            (install_node, (repo,)),
        ]
    if kind == "home-assistant":
        steps += [(make_env, (repo,)), (copy_ha_lint, (repo,)), (copy_ha_workflows, (repo,))]
    steps += [(write_gitignore, (repo,)), (install_hooks, (repo,))]
    if kind in ("frappe-app", "home-assistant"):
        steps += [(sync_claude, (repo,))]
    for step, step_args in steps:
        for line in step(*step_args):
            print("%s: %s" % (step.__name__, line))
    code, lines = script("check-env.py", repo, "--no-issues")
    for line in lines:
        print("check-env: %s" % line)
    if code == 0:
        print("setup-repo: check-env.py is clean")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
