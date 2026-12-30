#!/usr/bin/env python3
"""Does an app requirement clash with a frappe or erpnext v13 pin?

Spec: docs/specs/requirements-pins.md.

Usage:
    check-requirements.py [requirements.txt] [--upstream FILE ...]

Without --upstream, reads requirements.txt of frappe and erpnext on version-13
from GitHub. A clash: an exact pin (==) on one side does not match the other
side. Two ranges are not compared. Exit 0 no clash, 1 clash, 2 error.
Needs the `packaging` library. Python 3.8.
"""

import argparse
import sys
from urllib.request import urlopen

try:
    from packaging.requirements import InvalidRequirement, Requirement
    from packaging.utils import canonicalize_name
except ImportError:
    print("check-requirements: pip install packaging", file=sys.stderr)
    sys.exit(2)

UPSTREAM = {
    name: "https://raw.githubusercontent.com/frappe/%s/version-13/requirements.txt" % name
    for name in ("frappe", "erpnext")
}


def requirements(text):
    """(name, specifier) of each requirement line that names a package and applies here."""
    for line in text.splitlines():
        try:
            item = Requirement(line.split(" #")[0].strip())
        except InvalidRequirement:  # blank line, comment, pip option or bare URL
            continue
        if item.marker is None or item.marker.evaluate():
            yield canonicalize_name(item.name), item.specifier


def exact_pins(specifier):
    return [s.version for s in specifier if s.operator in ("==", "===") and not s.version.endswith(".*")]


def clash(ours, theirs):
    return any(not theirs.contains(v, prereleases=True) for v in exact_pins(ours)) or any(
        not ours.contains(v, prereleases=True) for v in exact_pins(theirs)
    )


def clashes(app_text, upstream_texts):
    app = list(requirements(app_text))
    for source, text in upstream_texts.items():
        for name, theirs in requirements(text):
            for app_name, ours in app:
                if app_name == name and clash(ours, theirs):
                    yield "%s: app %s, %s %s" % (name, ours or "any", source, theirs or "any")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def fetch(url):
    with urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("app", nargs="?", default="requirements.txt")
    parser.add_argument("--upstream", nargs="+", metavar="FILE")
    args = parser.parse_args(argv)
    try:
        app = read(args.app)
        if args.upstream:
            upstream = {path.rsplit("/", 1)[-1]: read(path) for path in args.upstream}
        else:
            upstream = {name: fetch(url) for name, url in UPSTREAM.items()}
    except (OSError, UnicodeDecodeError) as error:
        print("check-requirements: %s" % error, file=sys.stderr)
        return 2
    found = list(clashes(app, upstream))
    print("\n".join(found) or "No pin clash.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
