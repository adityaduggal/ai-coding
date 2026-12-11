"""Check that SSH to GitHub works, and say how to set it up.

Used by scripts/gh-ssh-check.py and the session hook scripts/env-prompt.py.
Only a repo with an SSH GitHub remote is checked. Python 3.8, no dependencies.
Set GH_SSH_CMD to use another ssh binary (for tests).
"""
import os
import re
import subprocess

DOCS = "https://docs.github.com/en/authentication/connecting-to-github-with-ssh"
SSH_URL = re.compile(r"^(git@github\.com:|ssh://git@github\.com/)")


def uses_ssh(repo):
	out = subprocess.run(["git", "-C", str(repo), "remote", "-v"], capture_output=True, text=True)
	return any(SSH_URL.match(line.split()[1]) for line in out.stdout.splitlines() if len(line.split()) > 1)


def problem(repo):
	"""One line that says why SSH to GitHub fails, or None when it works or is not needed."""
	if not uses_ssh(repo):
		return None
	command = [
		os.environ.get("GH_SSH_CMD", "ssh"), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
		"-o", "StrictHostKeyChecking=accept-new", "-T", "git@github.com",
	]
	try:
		result = subprocess.run(command, capture_output=True, text=True, timeout=20)
	except OSError:
		return "ssh is not installed or not on PATH"
	except subprocess.TimeoutExpired:
		return "cannot reach github.com on port 22 (timed out)"
	text = result.stdout + result.stderr
	if "successfully authenticated" in text:
		return None
	if "Permission denied" in text:
		return "GitHub rejected SSH: no SSH key is set up for this machine (Permission denied (publickey))"
	if "Host key verification failed" in text:
		return "SSH host key for github.com is not trusted (host key verification failed)"
	if "port 22" in text or "timed out" in text or "Could not resolve" in text:
		return "cannot reach github.com on port 22: %s" % text.strip().splitlines()[-1]
	return "ssh to github.com failed: %s" % (text.strip().splitlines() or ["no output"])[-1]


def guide():
	"""The first-time setup, for the agent to walk the user through."""
	return (
		"GitHub SSH is not set up. Hand-hold the user through the first setup, one step at a time. "
		"Say what the step does, ask the user to run it, wait for the result, then go on. "
		"Do not run ssh-keygen or gh auth login yourself: they ask questions, so the user types "
		"each command in the Claude Code prompt with a leading `!`, which runs it in this session.\n"
		"Docs: %s\n"
		"1. `! gh auth login -h github.com -p ssh`  Choose \"Generate a new SSH key\" and \"Login with a web browser\". "
		"gh makes the key and uploads it to the account. Use an empty passphrase on WSL, "
		"because no ssh-askpass is available in this session.\n"
		"2. `! ssh -T git@github.com`  Expect \"Hi <user>! You've successfully authenticated\". "
		"Answer yes if it asks to trust the host key.\n"
		"3. If step 2 times out, port 22 is blocked. Add this to ~/.ssh/config, then run step 2 again:\n"
		"   Host github.com\n     HostName ssh.github.com\n     Port 443\n     User git\n"
		"4. `! python3 ~/ai-coding/scripts/gh-ssh-check.py`  Prints nothing when SSH works.\n"
		"5. In each repo that still uses an https remote, change it: "
		"`! git remote set-url <remote> git@github.com:<owner>/<name>.git`" % DOCS
	)
