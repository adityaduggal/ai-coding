#!/usr/bin/env python3
"""Find personal ID numbers (PAN, Aadhaar, bank account) in text.

The repos are public, so these numbers must never reach a commit, an issue,
a pull request or a comment. The patterns are in standards/pii.json.

Usage:
	pii-scan.py --staged         added lines of the staged diff (pre-commit)
	pii-scan.py <file> ...       whole files (pre-commit passes file names)
	pii-scan.py -                text on stdin
	pii-scan.py --test           run the inline tests of every pattern

A line that contains "pii-scan: ignore" is skipped. Exits 1 when a number is
found. The output names the pattern and line, never the number itself.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = Path(__file__).resolve().parent.parent / "standards" / "pii.json"
IGNORE = "pii-scan: ignore"

# Verhoeff tables, used by UIDAI for the Aadhaar check digit.
D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
	[3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
	[6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
	[9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
	[8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
	[2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def verhoeff(number):
	digits = [int(c) for c in re.sub(r"\D", "", number)]
	check = 0
	for i, digit in enumerate(reversed(digits)):
		check = D[check][P[i % 8][digit]]
	return check == 0


VALIDATORS = {"verhoeff": verhoeff}


def load():
	patterns = json.loads(PATTERNS.read_text())["patterns"]
	for p in patterns:
		p["compiled"] = re.compile(p["regex"])
	return patterns


def scan_text(text, patterns, source="text"):
	"""Return one finding line per match. The number itself is not printed."""
	findings = []
	for number, line in enumerate(text.splitlines(), 1):
		if IGNORE in line:
			continue
		for p in patterns:
			for match in p["compiled"].finditer(line):
				validate = VALIDATORS.get(p.get("validate", ""))
				if validate and not validate(match.group(0)):
					continue
				findings.append(f"{source}:{number}: {p['message']} ({p['id']})")
	return findings


def staged_added_text():
	diff = subprocess.run(["git", "diff", "--cached", "-U0", "--no-color"], capture_output=True, text=True, check=True).stdout
	return "\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))


def run_tests(patterns):
	failures, count = [], 0
	for p in patterns:
		for expect, cases in p.get("tests", {}).items():
			for case in cases:
				count += 1
				if bool(scan_text(case, [p])) != (expect == "find"):
					failures.append(f"{p['id']}: expected {expect} for {case!r}")
	for failure in failures:
		print(f"pii-scan: FAIL {failure}")
	print(f"pii-scan: {count - len(failures)}/{count} tests passed")
	return 1 if failures else 0


def main(argv):
	patterns = load()
	if argv == ["--test"]:
		return run_tests(patterns)
	if argv == ["--staged"]:
		findings = scan_text(staged_added_text(), patterns, "staged diff")
	elif argv == ["-"]:
		findings = scan_text(sys.stdin.read(), patterns, "stdin")
	elif argv:
		findings = []
		for name in argv:
			findings += scan_text(Path(name).read_text(errors="replace"), patterns, name)
	else:
		print(__doc__)
		return 2
	for finding in findings:
		print(f"pii-scan: {finding}")
	if findings:
		print(f"pii-scan: remove the number, or add '{IGNORE}' to the line if it is test data.")
	return 1 if findings else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
