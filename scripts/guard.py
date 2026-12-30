#!/usr/bin/env python3
"""Check an agent command or file edit against the guardrail rules of its layers.

The rules are in standards/guardrails.json, grouped by layer. The layers of
the working repo come from scripts/lib/layers.py (global, repo type,
type:version), the same layers that load skills.

A command is split into shell segments (&&, ||, ;, |, newlines) with shlex,
so quoted text, such as an issue body that names a command, never matches.
Leading env assignments and the prefixes sudo, env, rtk, rtk bypass, command,
time and nohup are dropped. The string of `bash -c` is checked too.

Modes:
    guard.py                          Claude Code PreToolUse hook: JSON on stdin
    guard.py --check "<command>" [--cwd DIR]
    guard.py --check-edit <file path> [--cwd DIR]
    guard.py --test                   run the inline tests of every rule

A rule with "once_per_session": true asks only once for each session_id of the
hook. The CLI modes have no session, so they always report it.

--check and --check-edit exit 0 (allow), 1 (ask) or 2 (deny), for agent
tools that have no Claude Code hooks.

If the guard itself fails, it allows the action and prints the error on
stderr, so a bug cannot lock the agent out.
"""

import difflib
import fnmatch
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import cleargate  # noqa: E402
import costgate  # noqa: E402
import env  # noqa: E402
import layers  # noqa: E402
import ownerlabel  # noqa: E402
import skip  # noqa: E402
import timelimit  # noqa: E402
import wrappers  # noqa: E402

SEPARATORS = set("();<>|&\n")
SHELL_TOOLS = {"Bash", "PowerShell"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
WEB_TOOLS = {"WebSearch", "WebFetch"}
AGENT_TOOLS = {"Agent", "Task"}
RANK = {"allow": 0, "ask": 1, "deny": 2}


def tokens(command):
    lex = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    try:
        return list(lex)
    except ValueError:
        return command.split()


def strip_heredocs(command):
    """Drop heredoc bodies: they are data, not commands."""
    out, delimiter = [], None
    for line in command.split("\n"):
        if delimiter is not None:
            if line.strip() == delimiter:
                delimiter = None
            continue
        out.append(line)
        match = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?", line)
        if match:
            delimiter = match.group(1)
    return "\n".join(out)


def is_write_redirect(token):
    return bool(token) and set(token) <= set("<>&|") and ">" in token


# a backslash at the end of a line joins it with the next one; "\\" at the end does not
CONTINUATION = re.compile(r"(?<!\\)((?:\\\\)*)\\\n")


def parse(command, keep_env=False):
    """Return (segment, redirect targets) for each simple command, prefixes removed.

    The targets are the files the segment writes with >, >> or &>. With keep_env
    the prefixes (`env`, `sudo`) and the NAME=value words stay, so a rule can see
    `SKIP=ruff git commit`.
    """
    result, current, targets, state = [], [], [], None
    text = CONTINUATION.sub(r"\1", strip_heredocs(command))
    for token in tokens(text) + [";"]:
        if state == "write":
            targets.append(token)
            state = None
        elif state == "skip":
            state = None
        elif token and set(token) <= set("<>&") and set(token) & set("<>"):
            # A redirect: the next word is a file, not a command. ">&" followed by a
            # number or "-" duplicates a descriptor and writes nothing.
            state = "write" if is_write_redirect(token) and not token.endswith(">&") else "skip"
            if token.endswith(">&"):
                state = "dup"
        elif state == "dup":
            state = None
            if not re.fullmatch(r"\d+|-", token):
                targets.append(token)
        elif token and set(token) <= SEPARATORS:
            if current or targets:
                result.append((current, targets))
            current, targets = [], []
        else:
            current.append(token)
    cleaned = []
    for seg, written in result:
        if not keep_env:
            seg, _ = wrappers.strip(seg)
        inner = wrappers.shell_command(seg)
        if inner is not None:
            cleaned += parse(inner, keep_env)
            cleaned.append(([], written))
            continue
        cleaned.append((seg, written))
    return cleaned


def segments(command, keep_env=False):
    """Return each simple command as a token list, prefixes removed."""
    return [seg for seg, _ in parse(command, keep_env) if seg]


def raw_segments(command):
    """Each simple command with its wrappers, such as `timeout 60`."""
    return segments(command, keep_env=True)


def segment_text(seg):
    return " ".join(shlex.quote(t) if re.search(r"\s", t) else t for t in seg)


def current_branch(cwd):
    out = subprocess.run(
        ["git", "-C", str(cwd), "symbolic-ref", "--short", "HEAD"], capture_output=True, text=True
    )
    return out.stdout.strip()


def repo_root(cwd):
    out = subprocess.run(
        ["git", "-C", str(cwd), "rev-parse", "--show-toplevel"], capture_output=True, text=True
    )
    return Path(out.stdout.strip()) if out.returncode == 0 else Path(cwd)


def nearest_dir(path):
    """The closest existing folder of a path, which may not exist yet."""
    path = Path(path)
    while not path.is_dir() and path != path.parent:
        path = path.parent
    return path


def repo_of(path):
    """Root of the git repo that holds a path, or None when it is in no repo."""
    out = subprocess.run(
        ["git", "-C", str(nearest_dir(path)), "rev-parse", "--show-toplevel"], capture_output=True, text=True
    )
    return Path(out.stdout.strip()) if out.returncode == 0 else None


def layers_of(path):
    """Layers of the repo that holds a path. Outside every repo, only the global layer."""
    root = repo_of(path)
    return layers.resolve(root) if root else ["global"]


def args_after(seg, word):
    if word not in seg:
        return []
    return [t for t in seg[seg.index(word) + 1 :] if not t.startswith("-")]


def check_worktree_merged(seg, cwd):
    """Fire when worktree-check.py does not say the worktree is safe to remove."""
    paths = args_after(seg, "remove")
    if not paths:
        return True
    path = (Path(cwd) / os.path.expanduser(paths[0])).resolve()
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "worktree-check.py"), str(path)], capture_output=True
    )
    return result.returncode != 0


def check_no_pii(seg, cwd):
    """Fire when the command text, or a file it posts, holds a secret or a personal ID number.

    gitleaks does the scan with .gitleaks.toml. Without the binary the check does not
    fire: pre-commit and CI still catch it (docs/specs/gitleaks-pii.md).
    """
    binary = os.environ.get("GITLEAKS_BIN") or shutil.which("gitleaks")
    if not binary:
        return False
    texts = [" ".join(seg)]
    for flag in ("--body-file", "-F", "--file"):
        if flag in seg[:-1]:
            path = Path(cwd) / os.path.expanduser(seg[seg.index(flag) + 1])
            if path.is_file():
                texts.append(path.read_text(errors="replace"))
    command = [
        binary,
        "stdin",
        "--config",
        str(ROOT / ".gitleaks.toml"),
        "--no-banner",
        "--redact",
        "--log-level",
        "error",
    ]
    return any(
        subprocess.run(command, input=text, capture_output=True, text=True).returncode == 1 for text in texts
    )


def check_old_branches(seg, cwd):
    """Fire when branch-check.py finds an unfinished branch. If it cannot run, do not fire."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "branch-check.py"), str(cwd)], capture_output=True, text=True
    )
    return result.returncode == 1


def check_open_drafts(seg, cwd):
    """Fire when the user has an open draft PR other than this branch's. If gh cannot run, do not fire."""
    spec = importlib.util.spec_from_file_location("pr_preview", ROOT / "scripts" / "pr-preview.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return bool(module.draft_lines(str(cwd), current_branch(cwd)))


GIT_OPTION_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
VALUE_FLAGS = {
    "-m",
    "-F",
    "-C",
    "-c",
    "--message",
    "--file",
    "--reuse-message",
    "--reedit-message",
    "--author",
    "--date",
    "--fixup",
    "--squash",
}
HOOKED = {"commit", "merge", "push", "am", "rebase"}


def git_subcommand(seg):
    """(subcommand, arguments) of a git segment, or (None, [])."""
    i = 1
    while i < len(seg):
        if seg[i] in GIT_OPTION_WITH_VALUE:
            i += 2
        elif seg[i].startswith("-"):
            i += 1
        else:
            return seg[i], seg[i + 1 :]
    return None, []


def check_skip_hooks(seg, cwd):
    """Fire on --no-verify, and on -n of git commit. The value of -m and similar flags is text, not a flag."""
    sub, args = git_subcommand(seg)
    if sub not in HOOKED:
        return False
    skip_next = False
    for arg in args:
        if skip_next:
            skip_next = False
        elif arg in VALUE_FLAGS:
            skip_next = True
        elif arg == "--no-verify" or (sub == "commit" and re.match(r"^-[a-zA-Z]*n[a-zA-Z]*$", arg)):
            return True
    return False


def check_hook_installed(seg, cwd):
    """Fire when the repo has no pre-commit hook or no .pre-commit-config.yaml. If the check cannot run, do not fire."""
    try:
        spec = importlib.util.spec_from_file_location("check_env", ROOT / "scripts" / "check-env.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return bool(module.check_pre_commit({}, repo_root(cwd)))
    except Exception:
        return False


# flags of `gh issue create` whose next token is their value
GH_ISSUE_VALUE_FLAGS = {
    "-R",
    "--repo",
    "-t",
    "--title",
    "-b",
    "--body",
    "-F",
    "--body-file",
    "-a",
    "--assignee",
}
GH_ISSUE_VALUE_FLAGS |= {"-m", "--milestone", "-p", "--project", "-T", "--template", "--recover"}


def check_issue_priority(seg, cwd):
    """Fire on `gh issue create` without a priority label. Only the values of -l and --label count."""
    words, labels, helped = [], [], False
    rest = iter(seg[1:])
    for token in rest:
        if token in ("-l", "--label"):
            labels.append(next(rest, ""))
        elif token.startswith("--label="):
            labels.append(token[len("--label=") :])
        elif token.startswith("-l"):
            labels.append(token[2:].lstrip("="))
        elif token in GH_ISSUE_VALUE_FLAGS:
            next(rest, "")
        elif token in ("-h", "--help"):
            helped = True
        elif not token.startswith("-"):
            words.append(token)
    if helped or words[:1] != ["issue"] or words[1:2] not in (["create"], ["new"]):
        return False
    return not any(
        re.fullmatch(r"priority:P[0-3]", name.strip()) for value in labels for name in value.split(",")
    )


CHECKS = {
    "issue-priority": check_issue_priority,
    "owner-label": ownerlabel.adds_approved,
    "skip-hooks": check_skip_hooks,
    "hook-installed": check_hook_installed,
    "open-drafts": check_open_drafts,
    "old-branches": check_old_branches,
    "worktree-merged": check_worktree_merged,
    "no-pii": check_no_pii,
}


def load_rules(layer_names):
    config = json.loads((ROOT / "standards" / "guardrails.json").read_text())
    return [rule for name in layer_names for rule in config["layers"].get(name, [])]


def rule_fires(rule, seg, cwd):
    if rule.get("tool", "bash") != "bash" or not re.search(rule["match"], segment_text(seg)):
        return False
    if rule.get("when_branch") and not re.search(rule["when_branch"], current_branch(cwd)):
        return False
    if rule.get("check"):
        return CHECKS[rule["check"]](seg, cwd)
    return True


def decide(hits):
    """Combine rule hits into (action, reason). deny beats ask."""
    if not hits:
        return "allow", ""
    action = max((rule["action"] for rule in hits), key=RANK.get)
    reason = " ".join(f"[{rule['id']}] {rule['message']}" for rule in hits if rule["action"] == action)
    return action, reason


def git_dir_option(seg, cwd):
    """Folder named by `git -C <dir>`, else the current folder."""
    if seg[0] == "git" and "-C" in seg[1:-1]:
        return (Path(cwd) / os.path.expanduser(seg[seg.index("-C") + 1])).resolve()
    return Path(cwd)


def bash_write_targets(seg, written):
    """Files that a segment writes: redirect targets, sed -i files and tee files."""
    targets = list(written)
    if (
        seg
        and seg[0] == "sed"
        and any(t == "--in-place" or re.match(r"^-[a-zA-Z]*i", t) for t in seg[1:] if t.startswith("-"))
    ):
        files, scripted, skip = [], False, False
        for token in seg[1:]:
            if skip:
                skip = False
            elif token in ("-e", "-f", "--expression", "--file"):
                scripted, skip = True, True
            elif not token.startswith("-"):
                files.append(token)
        targets += files if scripted else files[1:]
    elif seg and seg[0] == "tee":
        targets += [t for t in seg[1:] if not t.startswith("-")]
    return [t for t in targets if not t.startswith("/dev/")]


ASSIGNMENT = re.compile(
    r"""(?:^|[;&|\n]\s*)([A-Za-z_]\w*)=(\$\(\s*mktemp(?:\s+-\w+)*\s*\)|"[^"$()`]*(?:\$\{?\w+\}?[^"$()`]*)*"|[^\s;&|()`'"]*)"""
)
VARIABLE = re.compile(r"\$\{(\w+)\}|\$(\w+)")


def variables(command):
    """Environment variables, plus the plain and mktemp assignments inside the command."""
    found = dict(os.environ)
    for name, value in ASSIGNMENT.findall(strip_heredocs(command)):
        if value.startswith("$("):
            found[name] = os.path.join(tempfile.gettempdir(), "mktemp")
        else:
            found[name] = expand(value.strip('"'), found)
    return found


def expand(path, found):
    """Replace $NAME and ${NAME}. An unknown name stays, so the path still counts as written."""
    return VARIABLE.sub(lambda m: found.get(m.group(1) or m.group(2), m.group(0)), path)


def check_command(command, cwd):
    """Check each segment against the layers of the repo that it works in.

    The folder follows a leading `cd` and `git -C`, so a command that targets
    another repo is checked with that repo's layers and branch.
    """
    hits, here, found = [], Path(cwd), variables(command)
    for raw in segments(command, keep_env=True):
        hits += [
            rule for rule in load_rules(layers_of(here)) if rule.get("raw") and rule_fires(rule, raw, here)
        ]
    for seg, written in parse(command):
        if seg and seg[0] == "cd" and len(seg) > 1:
            here = (here / os.path.expanduser(seg[1])).resolve()
            continue
        target = git_dir_option(seg, here) if seg else here
        rules = load_rules(layers_of(target))
        if seg:
            hits += [rule for rule in rules if not rule.get("raw") and rule_fires(rule, seg, target)]
        for path in bash_write_targets(seg, written):
            hits += edit_hits(expand(path, found), here, only={"env-check", "linter-defined"})
    return decide(hits)


# a write of Python code. Group 2 or 4 is the path, when it is a literal
PYTHON_WRITES = re.compile(
    r"""open\(\s*(?:(['"])([^'"\n]*)\1|[^,)\n]+),\s*(?:mode\s*=\s*)?['"][wax]"""
    r"""|(?:Path\(\s*(['"])([^'"\n]*)\3\s*\))?\.write_(?:text|bytes)\("""
)
MAX_DIFF = 500  # lines: a diff of longer texts can take longer than the hook may run


def changed_lines(old, new):
    before, after = old.splitlines(), new.splitlines()
    while before and after and before[-1] == after[-1]:
        before.pop(), after.pop()
    start = 0
    while start < min(len(before), len(after)) and before[start] == after[start]:
        start += 1
    before, after = before[start:], after[start:]
    if max(len(before), len(after)) > MAX_DIFF:
        return max(len(before), len(after))
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal")


def edit_size(tool_input, path):
    """Lines that an Edit, Write, MultiEdit or NotebookEdit call changes."""
    if "content" in tool_input:
        old = path.read_text(errors="replace") if path.is_file() else ""
        return changed_lines(old, tool_input["content"])
    edits = tool_input.get("edits") or [tool_input]
    return sum(
        changed_lines(e.get("old_string", ""), e.get("new_string", e.get("new_source", ""))) for e in edits
    )


def python_writes(seg, command, here):
    """Lines of Python code that writes a file: inline code, or a script outside every repo."""
    if not seg or not re.match(r"python[0-9.]*$", Path(seg[0]).name):
        return 0
    script = next((t for t in seg[1:] if not t.startswith("-")), "")
    if "-c" in seg or "<<" in command:
        code = command
    elif script.endswith(".py") and not repo_of(here / os.path.expanduser(script)):
        path = here / os.path.expanduser(script)
        code = path.read_text(errors="replace") if path.is_file() else ""
    else:
        return 0
    for found in PYTHON_WRITES.finditer(code):
        path = found.group(2) or found.group(4)
        if not path or repo_of(here / os.path.expanduser(path)):
            return len(code.splitlines())
    return 0


def repo_write(command, cwd):
    """(changed lines, folder) of the writes of a command into a repo. (0, cwd) when there are none."""
    here, found = Path(cwd), variables(command)
    size, where = 0, Path(cwd)
    for seg, written in parse(command):
        if seg and seg[0] == "cd" and len(seg) > 1:
            here = (here / os.path.expanduser(seg[1])).resolve()
            continue
        for path in bash_write_targets(seg, written):
            target = (here / os.path.expanduser(expand(path, found))).resolve()
            if repo_of(target):
                short_write = seg and seg[0] == "sed"
                size = max(size, 1 if short_write else len(command.splitlines()))
                where = nearest_dir(target)
        lines = python_writes(seg, command, here)
        if lines and repo_of(here):
            size, where = max(size, lines), here
    return size, where


def cost_hit(data, cwd):
    """(action, reason) of the cost rule (scripts/lib/costgate.py)."""
    tool, tool_input = data.get("tool_name"), data.get("tool_input", {})
    lines, where = 0, Path(cwd)
    if tool not in AGENT_TOOLS and not costgate.may_cost(data):
        return "allow", ""  # before any work: a cheap model writes without a question
    if tool in EDIT_TOOLS:
        path = where / os.path.expanduser(tool_input.get("file_path") or tool_input.get("notebook_path", ""))
        if repo_of(path):
            lines, where = edit_size(tool_input, path), nearest_dir(path.resolve())
    elif tool in SHELL_TOOLS:
        lines, where = repo_write(tool_input.get("command", ""), cwd)
    elif tool not in AGENT_TOOLS:
        return "allow", ""
    match = re.match(r"[a-z]+/(\d+)-", current_branch(where))
    git = ["git", "-C", str(where), "rev-parse", "--git-common-dir"]  # the same for all worktrees of a repo
    common = subprocess.run(git, capture_output=True, text=True).stdout.strip()
    repo = str((where / common).resolve()) if common else ""
    issue, tooling = costgate.Issue(repo, match.group(1) if match else None), "tooling" in layers_of(where)
    if tool in AGENT_TOOLS:
        return costgate.agent_gate(data, issue, tooling)
    return costgate.write_gate(data, lines, issue, tooling)


def edit_env_failures(path, cwd):
    """Failure lines of check-env.py for an edit inside the repo, or [] (also when the script cannot run)."""
    root = repo_root(cwd).resolve()
    target = Path(os.path.expanduser(str(path)))
    target = (Path(cwd) / target).resolve()
    if root != target and root not in target.parents:
        return []
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check-env.py"), str(root), "--no-issues"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 1:
        return []
    setup = "run python3 %s %s [--site SITE] to set the repo up" % (ROOT / "scripts" / "setup-repo.py", root)
    return result.stdout.strip().splitlines() + [setup]


def edit_sync_failures(path, cwd):
    """One line when the Claude settings of the repo are older than standards/claude-settings.json, else [].

    The user may skip it for a set time with AI_CODING_SKIP=sync-settings:<date> in .env (scripts/lib/skip.py).
    Skill links are not gated: a new worktree has none until sync-skills.py runs. env-prompt.py reports them.
    """
    root = repo_root(cwd).resolve()
    target = (Path(cwd) / Path(os.path.expanduser(str(path)))).resolve()
    if root != target and root not in target.parents:
        return []
    if "sync-settings" in skip.active(env.load(root)):
        return []
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "sync-settings.py"), str(root), "--check"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 1:
        return []
    return [
        "run python3 %s %s to bring the settings up to date" % (ROOT / "scripts" / "sync-settings.py", root),
        skip.hint("sync-settings"),
    ]


def edit_linter_failures(path, cwd):
    """One line when the repo defines no linter for the file, else []. Files outside the repo are free."""
    root = repo_root(cwd).resolve()
    target = (Path(cwd) / Path(os.path.expanduser(str(path)))).resolve()
    if root not in target.parents:
        return []
    config = json.loads((ROOT / "standards" / "linters.json").read_text())
    if any(fnmatch.fnmatch(target.name, pattern) for pattern in config["exempt"]):
        return []
    ids = config["extensions"].get(target.suffix.lower())
    where = "%s files" % target.suffix if target.suffix else "file %s" % target.name
    if ids is None:
        return [
            "no linter is defined for %s. Do not edit it: add a linter hook to .pre-commit-config.yaml and its extension to standards/linters.json"
            % where
        ]
    if "builtin" in ids:
        return []
    precommit = root / ".pre-commit-config.yaml"
    text = precommit.read_text() if precommit.is_file() else ""
    if not any(re.search(r"\bid:\s*%s\s*$" % re.escape(hook), text, re.M) for hook in ids):
        return [
            "no linter is defined for %s: .pre-commit-config.yaml needs a hook with id %s"
            % (where, " or ".join(ids))
        ]
    return []


def edit_new_file(path, cwd):
    """One line when the file does not exist yet, else []."""
    target = (Path(cwd) / Path(os.path.expanduser(str(path)))).resolve()
    return [] if target.exists() else ["new file"]


EDIT_CHECKS = {
    "env-check": edit_env_failures,
    "sync-drift": edit_sync_failures,
    "linter-defined": edit_linter_failures,
    "new-file": edit_new_file,
}


def edit_hits(path, cwd, only=None):
    """Rule hits for an edit. The repo comes from the edited file, not from the session folder."""
    target = (Path(cwd) / Path(os.path.expanduser(str(path)))).resolve()
    where = nearest_dir(target)
    hits = []
    for rule in load_rules(layers_of(where)):
        if rule.get("tool") != "edit" or not re.search(rule["path"], str(target)):
            continue
        if only and rule.get("check") not in only:
            continue
        if rule.get("check"):
            lines = EDIT_CHECKS[rule["check"]](target, where)
            if not lines:
                continue
            rule = dict(rule, message=rule["message"] + " " + "; ".join(lines))
        hits.append(rule)
    return hits


SKIP_ASSIGN = re.compile(skip.VARIABLE + r"\s*=")
SKIP_RULE = {
    "id": "skip-agent-edit",
    "action": "deny",
    "message": "Only the user sets %s in .env. Give the user the line to add; do not write it."
    % skip.VARIABLE,
}


def skip_edit_hits(path, tool_input):
    """A hit when an edit writes AI_CODING_SKIP into an .env file. Only the user may skip a step."""
    name = Path(str(path)).name
    if (name == ".env" or name.startswith(".env.")) and SKIP_ASSIGN.search(json.dumps(tool_input)):
        return [SKIP_RULE]
    return []


def check_edit(path, cwd):
    return decide(edit_hits(path, cwd))


def walk(value, key=""):
    """Every (key, value) pair of a JSON value, nested ones too."""
    if isinstance(value, dict):
        for name, item in value.items():
            yield from walk(item, name)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item, key)
    else:
        yield key, value


def call_entities(tool_input):
    """Entity ids named by a service call, in order, without repeats."""
    found = []
    for key, value in walk(tool_input):
        if key in ("entity_id", "entity_ids") and isinstance(value, str) and value not in found:
            found.append(value)
    return found


def call_detail(tool_input):
    """The call for an ask message: <domain>.<service> on <entities>."""
    domain, service = tool_input.get("domain"), tool_input.get("service")
    name = ".".join(str(part) for part in (domain, service) if part)
    entities = ", ".join(call_entities(tool_input))
    return " on ".join(part for part in (name, entities) if part) or "no domain or entity named"


def repo_critical_domains(cwd):
    """Domains a repo adds in policy/critical-domains.yaml, a `domains:` list. A repo never removes one."""
    root = repo_of(cwd)
    path = root / "policy" / "critical-domains.yaml" if root else None
    if not path or not path.is_file():
        return []
    return re.findall(r"^\s*-\s*([a-z0-9_]+)", path.read_text(), re.M)


def mcp_critical_domain(rule, tool_input, cwd):
    """The call when it names a critical domain, as "domain" or as an entity id. Else None."""
    text = json.dumps(tool_input).lower()
    for domain in list(rule["domains"]) + repo_critical_domains(cwd):
        if re.search(r'"domain"\s*:\s*"%s"' % re.escape(domain), text) or re.search(
            r"(?<![a-z0-9_.])%s\.[a-z0-9_]+" % re.escape(domain), text
        ):
            return call_detail(tool_input)
    return None


def mcp_group_target(rule, tool_input, cwd):
    """The call when it targets an area, a floor, a label, a device, "all" or two or more entities. Else None."""
    group_keys = ("area_id", "floor_id", "label_id", "device_id")
    if (
        any(key in group_keys and value for key, value in walk(tool_input))
        or "all" in call_entities(tool_input)
        or len(call_entities(tool_input)) > 1
    ):
        return call_detail(tool_input)
    return None


def mcp_approved_label(rule, tool_input, cwd):
    """The call when a value is the label `approved`. Else None."""
    text = json.dumps(tool_input).lower()
    return call_detail(tool_input) if '"%s"' % ownerlabel.LABEL in text else None


def mcp_github_page(rule, tool_input, cwd):
    """The call when it opens a page of github.com. Else None."""
    text = json.dumps(tool_input).lower()
    return call_detail(tool_input) if re.search(r"(?<![\w.-])(www\.)?github\.com\b", text) else None


MCP_CHECKS = {
    "critical-domain": mcp_critical_domain,
    "group-target": mcp_group_target,
    "approved-label": mcp_approved_label,
    "github-page": mcp_github_page,
}


def mcp_hits(tool, tool_input, cwd):
    """Rule hits for an MCP tool call. A rule names the tool with a regex on mcp__<server>__<tool>.

    A rule with unless_layer is skipped in a repo of that layer. A check returns the call as text,
    which goes into the message, or None."""
    repo_layers = layers_of(cwd)
    hits = []
    for rule in load_rules(repo_layers):
        if rule.get("tool") != "mcp" or not re.search(rule["name"], tool):
            continue
        if rule.get("unless_layer") in repo_layers:
            continue
        if rule.get("check"):
            detail = MCP_CHECKS[rule["check"]](rule, tool_input, cwd)
            if not detail:
                continue
            rule = dict(rule, message=rule["message"] + " Call: " + detail + ".")
        hits.append(rule)
    return hits


def web_hits(tool, model, cwd):
    """Rule hits for a web tool. `model` is the model of the caller, also in a subagent.

    An older Claude Code sends no model. Then no rule fires, because the caller may be allowed.
    """
    return [
        rule
        for rule in load_rules(layers_of(cwd))
        if rule.get("tool") == "web"
        and re.search(rule["name"], str(tool))
        and model
        and not re.search(rule["unless_model"], model)
    ]


def first_in_session(hits, session):
    """Drop the once-per-session asks that this session already got, and record the new ones.

    Nothing is recorded when a deny wins, because the user then never sees the ask.
    """
    if not session:
        return hits
    store = Path(tempfile.gettempdir()) / "ai-coding-guard"
    name = re.sub(r"[^A-Za-z0-9_-]", "_", session)
    markers = {
        r["id"]: store / f"{name}.{r['id']}"
        for r in hits
        if r.get("once_per_session") and r["action"] == "ask"
    }
    hits = [r for r in hits if r["id"] not in markers or not markers[r["id"]].exists()]
    if decide(hits)[0] == "ask":
        store.mkdir(exist_ok=True)
        for rule in hits:
            if rule["id"] in markers:
                markers[rule["id"]].touch()
    return hits


def run_tests():
    """Run each rule's inline tests against the rule's regex only (no checks, no branch)."""
    config = json.loads((ROOT / "standards" / "guardrails.json").read_text())
    failures, count = [], 0
    for layer, rules in config["layers"].items():
        for rule in rules:
            tests = rule.get("tests", {})
            if not tests:
                failures.append(f"{layer}/{rule['id']}: no tests")
            for expect, cases in tests.items():
                for case in cases:
                    count += 1
                    if rule.get("tool") in ("mcp", "web"):
                        hit = bool(re.search(rule["name"], case))
                    elif rule.get("tool") == "edit":
                        hit = bool(re.search(rule["path"], case))
                    else:
                        hit = any(
                            re.search(rule["match"], segment_text(seg))
                            for seg in segments(case, keep_env=bool(rule.get("raw")))
                        )
                    if hit != (expect != "allow"):
                        failures.append(f"{layer}/{rule['id']}: expected {expect} for {case!r}")
                    if expect in ("deny", "ask") and expect != rule["action"]:
                        failures.append(
                            f"{layer}/{rule['id']}: test says {expect}, rule action is {rule['action']}"
                        )
    for failure in failures:
        print(f"guard: FAIL {failure}")
    print(f"guard: {count - len(failures)}/{count} tests passed")
    return 1 if failures else 0


def starts_new_work(tool, tool_input, cwd):
    """After a merge: a new worktree or branch, a commit, or an edit in a repo. Notes outside a repo are fine."""
    if tool == "EnterWorktree":
        return True
    if tool in EDIT_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path", "")
        return repo_of(Path(cwd) / path) is not None
    if tool in SHELL_TOOLS:
        commands = segments(tool_input.get("command", ""))
        return any(cleargate.NEW_WORK.match(segment_text(seg)) for seg in commands)
    return False


def hook():
    data = json.load(sys.stdin)
    cwd = data.get("cwd") or os.getcwd()
    tool, tool_input = data.get("tool_name"), data.get("tool_input", {})
    if data.get("hook_event_name") == "PostToolUse":
        costgate.record_yes(data)
        return 0
    output = {}
    merged = cleargate.pending(data.get("session_id"))
    if merged and starts_new_work(tool, tool_input, cwd):
        action, reason = "deny", cleargate.denial(merged)
    elif tool in SHELL_TOOLS:
        action, reason = check_command(tool_input.get("command", ""), cwd)
        if tool == "Bash" and action != "deny":
            background = bool(tool_input.get("run_in_background"))
            problem, seconds = timelimit.check(tool_input["command"], background, raw_segments)
            line = timelimit.notice(seconds, tool_input.get("description"))
            if problem:
                action, reason = "deny", "[time-limit] %s (rules/time-limits.md)" % problem
            elif line and action == "allow":
                output["systemMessage"] = line
    elif tool in EDIT_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path", "")
        hits = first_in_session(edit_hits(path, cwd), data.get("session_id")) + skip_edit_hits(
            path, tool_input
        )
        action, reason = decide(hits)
    elif str(tool).startswith("mcp__"):
        action, reason = decide(mcp_hits(tool, tool_input, cwd))
    elif tool in WEB_TOOLS:
        action, reason = decide(web_hits(tool, data.get("model"), cwd))
    elif tool in AGENT_TOOLS:
        action, reason = "allow", ""
    else:
        return 0
    if action != "deny":
        cost, why = cost_hit(data, cwd)
        if RANK[cost] > RANK[action]:
            action, reason = cost, why
        elif cost == action == "ask":  # a yes answers both, so the owner sees both
            reason = "%s %s" % (reason, why)
    if action != "allow":
        output["hookSpecificOutput"] = {
            "hookEventName": "PreToolUse",
            "permissionDecision": action,
            "permissionDecisionReason": reason,
        }
    if output:
        print(json.dumps(output))
    return 0


def main(argv):
    if argv[:1] == ["--test"]:
        return run_tests()
    cwd = argv[argv.index("--cwd") + 1] if "--cwd" in argv else os.getcwd()
    if argv[:1] in (["--check"], ["--check-edit"]):
        fn = check_command if argv[0] == "--check" else check_edit
        action, reason = fn(argv[1], cwd)
        print(f"guard: {action}{': ' + reason if reason else ''}")
        return RANK[action]
    try:
        return hook()
    except Exception as error:  # fail open: a guard bug must not block all work
        print(f"guard: error, action allowed: {error}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
