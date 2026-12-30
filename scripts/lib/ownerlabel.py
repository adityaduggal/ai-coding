"""Find a command that puts the label `approved` on an issue. Only the owner does that (#207).

Knows gh issue, gh pr, gh api and curl to the GitHub API. A label that comes from a
variable or an unreadable file counts as `approved`, because nobody can check it.
"""

import json
import re
from pathlib import Path

LABEL = "approved"
ISSUE = re.compile(r"(^|/)issues(/[^/?]+)?(/labels)?/?(\?.*)?$")
# These name a label by its id, so the name is not in the command.
GRAPHQL = re.compile(r"addLabelsToLabelable|labelIds", re.I)
LABEL_FLAGS = ("--add-label", "--label", "-l")
METHOD_FLAGS = ("-X", "--method", "--request")
FIELD_FLAGS = ("-f", "-F", "--field", "--raw-field")
DATA_FLAGS = ("-d", "--data", "--data-raw", "--data-binary", "--data-ascii", "--json")


def adds_approved(seg, cwd):
    """True when the command adds the label. seg is the list of words of one command."""
    for position, word in enumerate(seg):
        name = re.split(r"[/\\]", word)[-1].lower()
        args = seg[position + 1 :]
        if name in ("gh", "gh.exe"):
            return from_gh(args, cwd)
        if name in ("curl", "curl.exe"):
            return from_curl(args, cwd)
    return False


def from_gh(args, cwd):
    while args and args[0].startswith("-"):
        args = args[2:] if args[0] in ("-R", "--repo") else args[1:]
    if args[:1] == ["api"]:
        return from_api(args[1:], cwd)
    if args[:1] in (["issue"], ["pr"]) and args[1:2] and args[1] in ("create", "new", "edit"):
        return any(is_approved(name) for value in values(args, LABEL_FLAGS) for name in value.split(","))
    return False


def from_api(args, cwd):
    if any(GRAPHQL.search(text) for text in [*args, *field_files(args, cwd)]):
        return True
    if reads_only(args) or not any(ISSUE.search(arg) for arg in args):
        return False
    pairs = [value.partition("=") for value in values(args, FIELD_FLAGS)]
    names = [value for key, _, value in pairs if key.startswith("labels")]
    for path in values(args, ("--input",)):
        names += payload_labels(read(path, cwd))
    return any(is_approved(name) for name in names)


def from_curl(args, cwd):
    if reads_only(args) or not any("api.github.com" in arg for arg in args):
        return False
    bodies = [read(value[1:], cwd) if value.startswith("@") else value for value in values(args, DATA_FLAGS)]
    if any(GRAPHQL.search(body or "") for body in bodies):
        return True
    if not any(ISSUE.search(arg) for arg in args):
        return False
    return any(is_approved(name) for body in bodies for name in payload_labels(body))


def reads_only(args):
    return any(value.upper() in ("GET", "DELETE") for value in values(args, METHOD_FLAGS))


def values(args, flags):
    """The values of the flags, as `--flag value`, `--flag=value`, `-fvalue` or `-f value`."""
    found, position = [], 0
    while position < len(args):
        word = args[position]
        if word in flags:
            found += args[position + 1 : position + 2]
            position += 1
        else:
            for flag in flags:
                if flag.startswith("--") and word.startswith(flag + "="):
                    found.append(word[len(flag) + 1 :])
                elif not flag.startswith("--") and word.startswith(flag) and not word.startswith("--"):
                    found.append(word[len(flag) :].lstrip("="))
        position += 1
    return found


def field_files(args, cwd):
    """The text of the files that `-F name=@file` and `--input file` name."""
    paths = [value.partition("=@")[2] for value in values(args, FIELD_FLAGS) if "=@" in value]
    return [read(path, cwd) or "" for path in paths + values(args, ("--input",))]


def read(path, cwd):
    """The text of a file, or None when it cannot be read, such as `-` for stdin."""
    try:
        return (Path(cwd) / Path(path).expanduser()).read_text(errors="replace")
    except (OSError, RuntimeError):
        return None


def payload_labels(text):
    """The label names of a JSON body. An unreadable body gives `approved`."""
    try:
        body = json.loads(text)
    except (TypeError, ValueError):
        return [LABEL]
    labels = body.get("labels", []) if isinstance(body, dict) else body
    labels = labels if isinstance(labels, list) else [labels]
    return [str(label.get("name")) if isinstance(label, dict) else str(label) for label in labels]


def is_approved(name):
    return name.strip().lower() == LABEL or "$" in name or "`" in name
