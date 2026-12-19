"""Decide which layers apply to a repo: global, its types, and type:version.

The rules live in standards/layers.json, so a new repo type or version source
needs no code change. Python 3.8, no third-party dependencies.
"""

import json
import re
import subprocess
from pathlib import Path

import env

STANDARDS = Path(__file__).resolve().parent.parent.parent / "standards"


def load(name):
    return json.loads((STANDARDS / name).read_text())


read_env = env.load


def current_branch(repo):
    try:
        return subprocess.run(
            ["git", "-C", str(repo), "symbolic-ref", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def detect_version(repo, rule, env):
    if env.get(rule.get("env", "")):
        return env[rule["env"]]
    pattern = rule.get("branch_pattern")
    if pattern:
        # CI checks out a detached HEAD, so also try the PR base and the pushed branch.
        for branch in (
            current_branch(repo),
            env.get("BASE_BRANCH", ""),
            env.get("GITHUB_BASE_REF", ""),
            env.get("GITHUB_REF_NAME", ""),
        ):
            match = re.match(pattern, branch)
            if match:
                return match.group(1)
    return None


def manifest_type(repo):
    """The `type` in <repo>/ai-coding.json, or None. A new repo has no files to detect yet."""
    try:
        return json.loads((Path(repo) / "ai-coding.json").read_text()).get("type")
    except (OSError, ValueError, AttributeError):
        return None


def resolve(repo, config=None):
    """Return the layers for a repo, most general first: ['global', 'frappe-app', 'frappe-app:13']."""
    repo = Path(repo)
    config = config or load("layers.json")
    env = read_env(repo)
    layers = ["global"]
    declared = manifest_type(repo)
    for name, rule in config.get("types", {}).items():
        if name != declared and not any(any(repo.glob(pattern)) for pattern in rule.get("detect_any", [])):
            continue
        layers.append(name)
        version = detect_version(repo, rule.get("version", {}), env)
        if version:
            layers.append(f"{name}:{version}")
    return layers


def enabled_jobs(repo, config_name="security-ci.json"):
    """Names of the CI jobs whose layers apply to the repo."""
    repo_layers = set(resolve(repo))
    jobs = load(config_name)["jobs"]
    return [job for job, job_layers in jobs.items() if repo_layers & set(job_layers)]


if __name__ == "__main__":
    import sys

    # layers.py <repo>          print the layers as JSON
    # layers.py <repo> --jobs   print the enabled security CI jobs as JSON
    target = sys.argv[1] if len(sys.argv) > 1 else "."
    print(json.dumps(enabled_jobs(target) if "--jobs" in sys.argv else resolve(target)))
