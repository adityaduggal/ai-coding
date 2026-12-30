#!/usr/bin/env python3
"""Claude Code UserPromptSubmit hook: check the environment before each message.

Only a frappe-app, home-assistant or tooling (ai-coding) repo is checked, except the gh poi hint,
which every repo type gets. Silent when all is well.

- Major: `check-env.py` fails. The agent sees the failures on every prompt,
  and is told to stop and tell the user. The guard also denies edits. When
  ai-coding.json or .env is missing, the message has the setup steps.
- Fix first: settings, skills and agent docs checks that ai-coding controls are
  out of date. Shown on every prompt until fixed.
- GitHub SSH: when SSH to GitHub fails, the agent gets the docs link and the
  first-time setup steps, once per session (scripts/lib/ghssh.py).
- After a merge: when the prompt says a PR is merged, the agent is told to run
  `after-merge.py` for the latest merged PR, once for each PR and session. Then new
  work stops until /clear, or until the user says `continue without clear`
  (scripts/lib/cleargate.py). Each prompt repeats this.
- Optional: commands the user may want to run (nvm use, .env drift, a branch
  that GitHub does not protect, merged branches not deleted on GitHub, gh poi). Shown once per session, so they cost no
  tokens on later prompts.

If the hook itself fails, it prints nothing and exits 0.
Python 3.8, no third-party dependencies. See docs/developer/env-check.md.
"""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import cleargate  # noqa: E402
import env  # noqa: E402
import ghssh  # noqa: E402
import layers  # noqa: E402
import skip  # noqa: E402

SLUG_TYPES = ("frappe-app", "home-assistant")  # types whose .env has GH_REPO
MERGED_WORD = re.compile(r"\bmerged\b", re.IGNORECASE)

spec = importlib.util.spec_from_file_location("check_env", ROOT / "scripts" / "check-env.py")
check_env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_env)


def run(args, cwd=None):
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None


def script_drifts(name, repo):
    """True when `<script> <repo> --check` exits 1."""
    result = run([sys.executable, str(ROOT / "scripts" / name), str(repo), "--check"])
    return bool(result) and result.returncode == 1


def script_line(name, repo):
    return "python3 %s/scripts/%s %s" % (ROOT, name, repo)


def sync_failures(repo, skipped=None):
    """Settings, skills and agent docs checks that ai-coding controls. The user fixes them before work.

    A step in `skipped` (AI_CODING_SKIP in .env, scripts/lib/skip.py) is left out. Each other line
    ends with the sentence that tells the user how to skip it.
    """
    skipped = skip.active(env.load(repo)) if skipped is None else skipped
    lines = []
    if "sync-settings" not in skipped and script_drifts("sync-settings.py", repo):
        lines.append(
            "Claude settings differ from standards/claude-settings.json: `%s`. %s"
            % (script_line("sync-settings.py", repo), skip.hint("sync-settings"))
        )
    if "sync-skills" not in skipped and script_drifts("sync-skills.py", repo):
        lines.append(
            "skills are not linked for this repo: `%s`. %s"
            % (script_line("sync-skills.py", repo), skip.hint("sync-skills"))
        )
    lint = None
    if "agent-docs" not in skipped:
        lint = run([sys.executable, str(ROOT / "scripts" / "agent-docs-lint.py"), str(repo)])
    if lint and lint.returncode == 1:
        lines += [
            "agent docs: " + line
            for line in lint.stdout.strip().splitlines()
            if line.strip() and "warning (vendored)" not in line
        ]
        lines.append("agent docs: " + skip.hint("agent-docs"))
    return lines


def optional_hints(repo):
    hints = []
    nvmrc = repo / ".nvmrc"
    if nvmrc.is_file():
        wanted = nvmrc.read_text().strip().lstrip("v")
        node = run(["node", "--version"])
        have = node.stdout.strip().lstrip("v") if node and node.returncode == 0 else ""
        if not have or not (have == wanted or have.startswith(wanted + ".") or wanted.startswith(have + ".")):
            hints.append("node is %s, .nvmrc says %s: `nvm install && nvm use`" % (have or "missing", wanted))
    manifest, _ = check_env.read_manifest(repo)
    # a tooling repo has no .env: its .env.example is a template for the apps
    if (manifest or {}).get("type") != "tooling" and script_drifts("env-sync.py", repo):
        hints.append(".env differs from .env.example: `%s`" % script_line("env-sync.py", repo))
    hints += protection_hints(repo)
    hints += cleanup_hints(repo)
    return hints


def cleanup_hints(repo):
    """Merged branches must be deleted: GitHub does the remote ones, gh poi the local ones."""
    manifest, error = check_env.read_manifest(repo)
    slug = env.load(repo).get("GH_REPO") if manifest and manifest["type"] in SLUG_TYPES else ""
    gh = os.environ.get("ENV_PROMPT_GH", "gh")
    if not slug or not shutil.which(gh):
        return poi_hints()
    hints = []
    setting = run([gh, "api", "repos/%s" % slug, "--jq", ".delete_branch_on_merge"])
    if setting and setting.returncode == 0 and setting.stdout.strip() == "false":
        hints.append(
            "merged branches are not deleted on GitHub: `gh api -X PATCH repos/%s -F delete_branch_on_merge=true`"
            % slug
        )
    return hints + poi_hints()


def poi_hints():
    """gh poi deletes local branches whose PR is merged. Needed in every repo type."""
    gh = os.environ.get("ENV_PROMPT_GH", "gh")
    if not shutil.which(gh):
        return []
    extensions = run([gh, "extension", "list"])
    if extensions and extensions.returncode == 0 and "gh-poi" not in extensions.stdout:
        return [
            "gh poi (deletes local branches whose PR is merged, never the others) is not installed: `gh extension install seachicken/gh-poi`"
        ]
    return []


def protection_hints(repo):
    """Protected branches that GitHub does not protect. Skipped when gh or the manifest is not usable."""
    manifest, error = check_env.read_manifest(repo)
    slug = env.load(repo).get("GH_REPO") if manifest and manifest["type"] in SLUG_TYPES else ""
    gh = os.environ.get("ENV_PROMPT_GH", "gh")
    if not slug or not shutil.which(gh):
        return []
    hints = []
    for branch in manifest["protected_branches"]:
        if "*" in branch:
            continue
        result = run([gh, "api", "repos/%s/branches/%s/protection" % (slug, branch)])
        if result and result.returncode != 0 and "Branch not protected" in result.stderr + result.stdout:
            hints.append("%s is not protected on GitHub: see docs/developer/branch-protection.md" % branch)
    return hints


def first_time(session, repo):
    """True once for each session and repo. Without a session id, always true."""
    if not session:
        return True
    state = Path(os.environ.get("ENV_PROMPT_STATE") or tempfile.gettempdir()) / "ai-coding-env-prompt"
    marker = state / hashlib.sha1(("%s|%s" % (session, repo)).encode()).hexdigest()
    if marker.exists():
        return False
    state.mkdir(parents=True, exist_ok=True)
    marker.write_text("")
    return True


def merged_hint(repo, prompt, session):
    """Tells the agent to run after-merge.py when the user says a PR is merged (rules/gh-workflow.md, step 7)."""
    gh = os.environ.get("ENV_PROMPT_GH", "gh")
    if not MERGED_WORD.search(prompt or "") or not shutil.which(gh):
        return ""
    result = run(
        [gh, "pr", "list", "--state", "merged", "--limit", "1", "--json", "number,mergedAt"], cwd=repo
    )
    try:
        latest = json.loads(result.stdout)[0] if result and result.returncode == 0 else {}
        number = latest.get("number")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        number = None
    if not number or not first_time(session, "after-merge-%s-%s" % (repo, number)):
        return ""
    cleargate.arm(session, number, latest.get("mergedAt"))
    return (
        "PR #%s is merged. Run `python3 %s/scripts/after-merge.py %s` now, before anything else. Then comment "
        "on each linked issue, tick the finished tasks, close an issue when its tasks are done, update the epic, "
        "then stop and ask the user to run /clear (rules/gh-workflow.md, step 7)." % (number, ROOT, number)
    )


def setup_steps(repo):
    script = lambda name, *rest: " ".join(["python3 %s/scripts/%s %s" % (ROOT, name, repo), *rest])  # noqa: E731
    return (
        "Set up this app (docs/developer/env-check.md). Give the user these commands:\n"
        "1. `%s`  writes .env.example and ai-coding.json. Edit the values, then commit both.\n"
        "2. `%s`  creates .env and git-ignores it.\n"
        "3. `%s`  writes the Claude settings and this hook.\n"
        "4. `%s`  links the skills for this repo.\n"
        "5. `pre-commit install`\n"
        "6. `%s`  prints nothing when all is right."
        % (
            script("env-sync.py", "--init"),
            script("env-sync.py"),
            script("sync-settings.py"),
            script("sync-skills.py"),
            script("check-env.py"),
        )
    )


def message(repo, session):
    parts = []
    failed = check_env.failures(repo, allow_detached=True)
    if failed:
        parts.append(
            "ENV CHECK FAILED (rules/env-check.md). Do not change code. Tell the user these lines and the fix:\n"
            + "\n".join("- " + line for line in failed)
        )
        if any("not found" in line and ("ai-coding.json" in line or ".env" in line) for line in failed):
            parts.append(setup_steps(repo))
    skipped = skip.active(env.load(repo))
    fix_first = sync_failures(repo, skipped)
    if fix_first:
        parts.append(
            "Fix before work (ai-coding controls these). Give the user the commands:\n"
            + "\n".join("- " + line for line in fix_first)
        )
    if first_time(session, repo):
        if skipped:
            parts.append(
                "Skipped by AI_CODING_SKIP in .env (the user set it): "
                + ", ".join("%s until %s" % item for item in sorted(skipped.items()))
            )
        ssh = None if "gh-ssh" in skipped else ghssh.diagnose(repo)
        if ssh:
            parts.append("GitHub SSH problem: %s.\n%s" % (ssh[1], ghssh.guide(ssh[0], ghssh.key_of(ssh[1]))))
        hints = optional_hints(repo)
        if hints:
            parts.append(
                "Optional, for the user to run if wanted:\n" + "\n".join("- " + hint for hint in hints)
            )
    return "\n\n".join(parts)


def main():
    data = json.load(sys.stdin)
    out = run(["git", "-C", data.get("cwd") or os.getcwd(), "rev-parse", "--show-toplevel"])
    if not out or out.returncode != 0:
        return 0
    repo = Path(out.stdout.strip())
    session = data.get("session_id", "")
    merged = merged_hint(repo, data.get("prompt", ""), session)
    stop = cleargate.reminder(session, data.get("prompt", ""))
    if not {"frappe-app", "tooling", "home-assistant"} & set(layers.resolve(repo)):
        hints = poi_hints() if first_time(data.get("session_id", ""), repo) else []
        text = (
            "Optional, for the user to run if wanted:\n" + "\n".join("- " + hint for hint in hints)
            if hints
            else ""
        )
    else:
        text = message(repo, session)
    text = "\n\n".join(part for part in (text, merged, stop) if part)
    if text:
        print(
            json.dumps(
                {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}
            )
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # fail open: a hook bug must not block a prompt
        print("env-prompt: error, skipped: %s" % error, file=sys.stderr)
        sys.exit(0)
