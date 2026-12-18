"""Which git remote a branch uses. Never assume `origin`: an app repo may only have `upstream`.

Python 3.8, no third-party dependencies.
"""

import subprocess


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True).stdout.strip()


def remote_of(repo, branch="", base=""):
    """The remote of the branch, else of the base branch, else upstream, origin or the first one."""
    names = git(repo, "remote").split()
    for name in (branch, base):
        found = git(repo, "config", "branch.%s.remote" % name) if name else ""
        if found in names:
            return found
    for found in ("upstream", "origin"):
        if found in names:
            return found
    return names[0] if names else "origin"
