#!/usr/bin/env python3
"""Run the tests of ai-coding in parallel, with a time limit.

Usage:
    run-tests.py [pytest arguments]     default: tests

Takes about 40 seconds. `python3 -m unittest discover` takes more than 2 minutes.
Uses pytest when it is installed, else uv fetches it. Stops after 180 seconds
with exit code 124. Python 3.8.
"""

import importlib.util
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 180


def main(argv):
    if importlib.util.find_spec("pytest") and importlib.util.find_spec("xdist"):
        python = [sys.executable]
    elif shutil.which("uv"):
        python = ["uv", "run", "--no-project", "--with-requirements", "requirements-ci.txt", "python"]
    else:
        print("run-tests: install uv, or pip install -r requirements-ci.txt", file=sys.stderr)
        return 2
    return run([*python, "-m", "pytest", "-q", "-n", "auto", *(argv or ["tests"])], LIMIT)


def run(command, limit):
    """The exit code of the command. At the limit, stop it with all its children."""
    process = subprocess.Popen(command, cwd=str(ROOT), start_new_session=True)
    try:
        return process.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        print("run-tests: stopped after %d seconds" % limit, file=sys.stderr)
        return 124
    except KeyboardInterrupt:
        return 130
    finally:
        # Also after Ctrl+C: the tests run in their own process group.
        if process.poll() is None:
            stop(process)


def stop(process):
    if hasattr(os, "killpg"):
        os.killpg(process.pid, signal.SIGKILL)
    else:
        process.kill()
    process.wait()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
