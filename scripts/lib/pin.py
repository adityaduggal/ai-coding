"""Find the ai-coding commit that a repo pins. Python 3.8, no third-party dependencies."""

import subprocess


def pin_sha(root, path):
    """The commit of ai-coding's default branch to pin, or None when it has no `path` yet."""
    for ref in ("origin/HEAD", "origin/master", "origin/main"):
        sha = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", "-q", ref + "^{commit}"],
            capture_output=True,
            text=True,
        ).stdout.strip()
        if sha:
            has = subprocess.run(
                ["git", "-C", str(root), "cat-file", "-e", "%s:%s" % (sha, path)], capture_output=True
            )
            return sha if has.returncode == 0 else None
    return None
