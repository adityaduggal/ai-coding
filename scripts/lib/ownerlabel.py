"""Find a command that puts the label `approved` on an issue. Only the owner does that (#207).

Knows gh issue, gh pr, gh label, gh api, curl and other HTTP clients. A label that comes
from a variable or an unreadable file counts as `approved`, because nobody can check it.
It also denies the ways around these checks: a gh alias, and reading the GitHub token.
"""

import json
import re
from pathlib import Path

LABEL = "approved"
ISSUE = re.compile(r"(^|/)issues(/[^/?]+)?(/labels)?/?(\?.*)?$")
LABEL_PATH = re.compile(r"(^|/)repos/[^/]+/[^/]+/labels/[^/?]+")
# These name a label by its id, so the name is not in the command.
GRAPHQL = re.compile(r"addLabelsToLabelable|labelIds", re.I)
LABEL_FLAGS = ("--add-label", "--label", "-l")
METHOD_FLAGS = ("-X", "--method", "--request")
FIELD_FLAGS = ("-f", "-F", "--field", "--raw-field")
DATA_FLAGS = (
    "-d",
    "--data",
    "--data-raw",
    "--data-binary",
    "--data-ascii",
    "--data-urlencode",
    "--json",
)
# gh keeps the token here. With the token, any program can add the label.
TOKEN_FILE = re.compile(r"gh[/\\]+hosts\.yml")
# An alias hides the command from the other checks.
ALIAS_RISK = re.compile(r"label|\bapi\b|\bissue\b|\bpr\b", re.I)
# Inline code and other clients that can write to GitHub.
CLIENTS = re.compile(r"^(python[\d.]*|node|ruby|perl|wget|http|https|xh)(\.exe)?$")
GITHUB_WRITE = re.compile(
    r"api\.github\.com|add-label|addLabelsToLabelable|labelIds|\bgh\b.*\b(api|issue)\b", re.I | re.S
)


def adds_approved(seg, cwd):
    """True when the command adds the label, or opens a way to add it. seg is the words of one command."""
    if any(TOKEN_FILE.search(word) for word in seg):
        return True
    for position, word in enumerate(seg):
        name = re.split(r"[/\\]", word)[-1].lower()
        args = seg[position + 1 :]
        if name in ("gh", "gh.exe"):
            return from_gh(args, cwd)
        if name in ("curl", "curl.exe"):
            return from_curl(args, cwd)
        if name in ("git", "git.exe") and "credential" in args[:3] and "fill" in args:
            return True
        if CLIENTS.match(name):
            code = " ".join(args)
            return LABEL in code.lower() and bool(GITHUB_WRITE.search(code))
    return False


def from_gh(args, cwd):
    args = without_repo(args)
    if args[:1] == ["api"]:
        return from_api(args[1:], cwd)
    if args[:2] == ["auth", "token"]:
        return True
    if args[:2] == ["auth", "status"]:
        return any(arg in ("-t", "--show-token") for arg in args)
    if args[:2] == ["alias", "import"]:
        return True
    if args[:2] == ["alias", "set"]:
        return "-" in args or any(ALIAS_RISK.search(arg) for arg in args[3:])
    if args[:2] == ["label", "edit"]:  # a rename puts the new name on every issue with the label
        return any(is_approved(name) for name in values(args, ("--name", "-n")))
    if args[:1] in (["issue"], ["pr"]) and args[1:2] and args[1] in ("create", "new", "edit"):
        return any(is_approved(name) for value in values(args, LABEL_FLAGS) for name in value.split(","))
    return False


def without_repo(args):
    """gh takes `-R owner/repo` at any place, also before the subcommand."""
    found, position = [], 0
    while position < len(args):
        if args[position] in ("-R", "--repo"):
            position += 2
            continue
        if not args[position].startswith(("--repo=", "-R")):
            found.append(args[position])
        position += 1
    return found


def from_api(args, cwd):
    if any(GRAPHQL.search(text) for text in [*args, *field_files(args, cwd)]):
        return True
    if reads_only(args) or not any(ISSUE.search(arg) or LABEL_PATH.search(arg) for arg in args):
        return False
    pairs = [value.partition("=") for value in values(args, FIELD_FLAGS)]
    names = [value for key, _, value in pairs if key.startswith("labels") or key == "new_name"]
    for path in values(args, ("--input",)):
        names += payload_labels(read(path, cwd))
    return any(is_approved(name) for name in names)


def from_curl(args, cwd):
    github = any("api.github.com" in arg for arg in args)
    if reads_only(args) or not (github or any("$" in arg or "`" in arg for arg in args)):
        return False
    bodies = [read(value[1:], cwd) if value.startswith("@") else value for value in values(args, DATA_FLAGS)]
    if any(GRAPHQL.search(body or "") for body in bodies):
        return True
    if not github:  # the address is a variable: only a body that names the label counts
        return any('"labels"' in (body or "") and LABEL in body.lower() for body in bodies)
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
