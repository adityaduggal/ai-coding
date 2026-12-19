"""Check that SSH to GitHub works, and say how to set it up.

Used by scripts/gh-ssh-check.py and the session hook scripts/env-prompt.py.
Only a repo with an SSH GitHub remote is checked. Python 3.8, no dependencies.
Set GH_SSH_CMD to use another ssh binary (for tests).
"""

import os
import re
import shlex
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CHECK = ROOT / "scripts" / "gh-ssh-check.py"
DOCS = "https://docs.github.com/en/authentication/connecting-to-github-with-ssh"
KEY_OFFERED = re.compile(r"Offering public key: (\S+)")
SSH_URL = re.compile(r"^(git@github\.com:|ssh://git@github\.com/)")


def uses_ssh(repo):
    out = subprocess.run(["git", "-C", str(repo), "remote", "-v"], capture_output=True, text=True)
    return any(SSH_URL.match(line.split()[1]) for line in out.stdout.splitlines() if len(line.split()) > 1)


def ssh_command(repo):
    """The ssh that git uses: GH_SSH_CMD, else core.sshCommand of the repo, else ssh."""
    if os.environ.get("GH_SSH_CMD"):
        return [os.environ["GH_SSH_CMD"]]
    out = subprocess.run(
        ["git", "-C", str(repo), "config", "--get", "core.sshCommand"], capture_output=True, text=True
    )
    return shlex.split(out.stdout.strip(), posix=os.name != "nt") or ["ssh"]


def diagnose(repo):
    """(kind, one-line message), or None when SSH works or is not needed.

    kind is one of: no-ssh, unreachable, host-key, no-key (nothing offered to
    GitHub), not-on-account (a key was offered and refused), locked (GitHub
    accepts the key, but it has a passphrase and is not loaded in ssh-agent),
    other.
    """
    if not uses_ssh(repo):
        return None
    command = [
        *ssh_command(repo),
        "-v",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=5",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-T",
        "git@github.com",
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=20)
    except OSError:
        return "no-ssh", "ssh is not installed or not on PATH"
    except subprocess.TimeoutExpired:
        return "unreachable", "cannot reach github.com on port 22 (timed out)"
    text = result.stdout + result.stderr
    if "successfully authenticated" in text:
        return None
    offered = KEY_OFFERED.search(text)
    key = offered.group(1) if offered else ""
    if "Permission denied" in text:
        if "Server accepts key" in text:
            return (
                "locked",
                "GitHub accepts the key %s, but it has a passphrase and is not loaded in ssh-agent" % key,
            )
        if offered:
            return "not-on-account", "GitHub refused the key %s: it is not on your account" % key
        return "no-key", "no SSH key is set up for this machine (nothing was offered to GitHub)"
    if "Host key verification failed" in text:
        return "host-key", "SSH host key for github.com is not trusted (host key verification failed)"
    if "port 22" in text or "timed out" in text or "Could not resolve" in text:
        return "unreachable", "cannot reach github.com on port 22: %s" % text.strip().splitlines()[-1]
    return "other", "ssh to github.com failed: %s" % (text.strip().splitlines() or ["no output"])[-1]


def problem(repo):
    """The message of diagnose(), or None."""
    found = diagnose(repo)
    return found[1] if found else None


def key_of(message):
    """The key path named in a diagnose() message, or an empty string."""
    found = re.search(r"key ([/~]\S+)", message)
    return found.group(1).rstrip(",:;.") if found else ""


HAND_HOLD = (
    "Hand-hold the user through this, one step at a time. "
    "Say what the step does, ask the user to run it, wait for the result, then go on. "
    "Do not run these yourself: they ask questions, so the user types each command "
    "in the Claude Code prompt with a leading `!`, which runs it in this session, unless the step says "
    "to use a separate terminal. A `!` command has no terminal, so a command that asks for a passphrase fails there.\n"
)


def guide(kind="no-key", key=""):
    """The steps for one kind of failure, for the agent to walk the user through."""
    key = key or "~/.ssh/id_ed25519"
    if kind == "locked":
        sock = os.environ.get("SSH_AUTH_SOCK")
        load = (
            "SSH_AUTH_SOCK=%s ssh-add %s" % (sock, key)
            if sock
            else 'eval "$(ssh-agent -s)" && ssh-add %s' % key
        )
        return (
            "GitHub SSH: the key is on the account but locked. %s"
            "Do not make a new key. A `!` command has no terminal, so ssh-add cannot ask for the passphrase "
            "there (it fails with ssh_askpass: No such file or directory).\n"
            "1. In a separate terminal (a normal WSL shell, not the Claude Code prompt) run: `%s`  "
            "It asks for the key passphrase once and loads the key into the agent that this session uses. "
            "(No agent in this session? The command starts one, but then start Claude Code from that same shell.)\n"
            '2. `! ssh -T git@github.com`  Expect "Hi <user>! You\'ve successfully authenticated".\n'
            "3. `! python3 %s`  Prints nothing when SSH works.\n"
            "The agent forgets the key when WSL restarts: run step 1 again then." % (HAND_HOLD, load, CHECK)
        )
    if kind == "not-on-account":
        return (
            "GitHub SSH: GitHub refused the key, so it is not on the account. %s"
            "1. `! gh auth refresh -h github.com -s admin:public_key`  Gives gh the scope to add a key. "
            "Opens a device-code page.\n"
            '2. `! gh ssh-key add %s.pub --title "<machine name>"`  Uploads the public key.\n'
            '3. `! ssh -T git@github.com`  Expect "Hi <user>! You\'ve successfully authenticated".\n'
            "4. `! python3 %s`  Prints nothing when SSH works." % (HAND_HOLD, key, CHECK)
        )
    return (
        "GitHub SSH is not set up. %s"
        "Docs: %s\n"
        '1. `! gh auth login -h github.com -p ssh`  Choose "Generate a new SSH key" and "Login with a web browser". '
        "gh makes the key and uploads it to the account. Use an empty passphrase on WSL, "
        "because no ssh-askpass is available in this session. A key with a passphrase must be loaded "
        "with `ssh-add <key>` first.\n"
        '2. `! ssh -T git@github.com`  Expect "Hi <user>! You\'ve successfully authenticated". '
        "Answer yes if it asks to trust the host key.\n"
        "3. If step 2 times out, port 22 is blocked. Add this to ~/.ssh/config, then run step 2 again:\n"
        "   Host github.com\n     HostName ssh.github.com\n     Port 443\n     User git\n"
        "4. `! python3 %s`  Prints nothing when SSH works.\n"
        "5. In each repo that still uses an https remote, change it: "
        "`! git remote set-url <remote> git@github.com:<owner>/<name>.git`" % (HAND_HOLD, DOCS, CHECK)
    )
