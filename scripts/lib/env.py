"""Load the values of <repo>/.env. Every ai-coding script reads them here.

Python 3.8, no third-party dependencies. The process environment wins over
the file, so a shell can override one value for one run.
"""
import os
import re
from pathlib import Path

LINE = re.compile(r"^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$")


class EnvError(Exception):
	"""A required value is missing. The message is one line."""


def load(repo):
	"""All values from <repo>/.env, then the process environment on top."""
	values = {}
	env_file = Path(repo) / ".env"
	if env_file.is_file():
		for line in env_file.read_text().splitlines():
			match = LINE.match(line)
			if match:
				values[match.group(1)] = match.group(2).strip("\"'")
	return {**values, **os.environ}


def require(repo, names):
	"""Return {name: value} for names. Raise EnvError when one is missing or empty."""
	values = load(repo)
	missing = [name for name in names if not values.get(name)]
	if missing:
		hint = "" if (Path(repo) / ".env").is_file() else "; .env not found, copy .env.example"
		raise EnvError("missing or empty in .env: " + ", ".join(missing) + hint)
	return {name: values[name] for name in names}
