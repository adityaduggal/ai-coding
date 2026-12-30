"""What the cleanup scripts share about the gh extension gh poi (seachicken/gh-poi).

`gh poi` deletes the local branches whose pull request is merged, and their
clean, unlocked worktrees (v0.18). Python 3.8, no third-party dependencies.
"""

import subprocess

INSTALL = "gh extension install seachicken/gh-poi"


def warning(repo):
    """A comment line to print before `gh poi`, or None.

    With several remotes and no origin, gh poi takes one in random order and runs git remote prune on it."""
    result = subprocess.run(["git", "-C", str(repo), "remote"], capture_output=True, text=True)
    names = result.stdout.split()
    if len(names) < 2 or "origin" in names:
        return None
    return "# Warning: %d remotes and no origin (%s): gh poi takes one at random and prunes it." % (
        len(names),
        ", ".join(names),
    )


def installed(gh):
    """True or False from the extension list of gh, None when gh fails."""
    try:
        result = subprocess.run([gh, "extension", "list"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return "gh-poi" in result.stdout if result.returncode == 0 else None


def clean_command(check, path):
    """Command that drops what the settings sync wrote in a worktree, or None.

    A dirty worktree is not removed, by git or by gh poi. check is worktree-check.py."""
    if not check.auto_applied(path):
        return None
    tracked = subprocess.run(
        ["git", "-C", str(path), "ls-files", "--error-unmatch", ".claude/settings.json"], capture_output=True
    )
    return (
        "git -C %s checkout -- .claude/settings.json" % path
        if tracked.returncode == 0
        else "rm %s/.claude/settings.json" % path
    )
