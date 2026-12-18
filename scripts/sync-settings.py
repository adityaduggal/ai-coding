#!/usr/bin/env python3
"""Write the common Claude Code settings from standards/claude-settings.json.

    sync-settings.py --global [--check]     global layer into ~/.claude/settings.json
    sync-settings.py <repo> [--check]       type layers into <repo>/.claude/settings.json

Only the keys in the layer are changed. Other keys (theme, plugins)
stay. Rules for merging:
- an object is merged key by key
- a list gets the missing items, and keeps the items it already has
- a hook entry with the same commands as a managed one is replaced, so a
  changed matcher or timeout does not leave a copy behind
- any other value is replaced
- an item in the layer's "retired" list is removed first

A backup is written to <file>.bak before the first change, unless git
tracks the file. --check prints
what would change and exits 1, without writing.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import layers  # noqa: E402

CONFIG = ROOT / "standards" / "claude-settings.json"


def hook_commands(item):
    if isinstance(item, dict) and isinstance(item.get("hooks"), list):
        return tuple(sorted(str(h.get("command")) for h in item["hooks"] if isinstance(h, dict)))
    return None


def same_command(a, b):
    """Treat /home/u/x and $HOME/x as the same command, so an old absolute path is replaced."""
    home = os.path.expanduser("~")
    norm = lambda cmds: tuple(
        c.replace('"$HOME', '"' + home).replace("$HOME", home).replace('"', "") for c in cmds
    )
    return a is not None and b is not None and norm(a) == norm(b)


def merge_list(current, managed):
    result = list(current)
    for item in managed:
        key = hook_commands(item)
        match = next(
            (i for i, old in enumerate(result) if key and same_command(hook_commands(old), key)), None
        )
        if match is not None:
            result[match] = item
        elif item not in result:
            result.append(item)
    if any(hook_commands(i) for i in managed):
        # keep the managed hook entries first, in their order: the guard must run before others
        managed_keys = [hook_commands(i) for i in managed]
        first = [i for k in managed_keys for i in result if hook_commands(i) == k]
        result = first + [i for i in result if i not in first]
    return result


def merge(current, managed):
    if isinstance(current, dict) and isinstance(managed, dict):
        out = dict(current)
        for key, value in managed.items():
            out[key] = merge(current.get(key), value) if key in current else value
        return out
    if isinstance(current, list) and isinstance(managed, list):
        return merge_list(current, managed)
    return managed


def layer_settings(names, section="layers"):
    config = json.loads(CONFIG.read_text()).get(section, {})
    result = {}
    for name in names:
        result = merge(result, config.get(name, {}))
    return result


def prune(current, retired):
    """Remove the retired list items. A retired hook entry matches by its commands."""
    if isinstance(current, dict) and isinstance(retired, dict):
        return {
            key: prune(value, retired[key]) if key in retired else value for key, value in current.items()
        }
    if isinstance(current, list) and isinstance(retired, list):
        keys = [hook_commands(item) for item in retired]
        return [
            item
            for item in current
            if item not in retired and not any(key and same_command(hook_commands(item), key) for key in keys)
        ]
    return current


def apply(current, names):
    """The settings of a target after the retired items are removed and the layers merged in."""
    return merge(prune(current, layer_settings(names, "retired")), layer_settings(names))


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def repo_layers(repo):
    return [n for n in layers.resolve(Path(repo)) if n != "global"]


def auto_applied(repo):
    """True when .claude/settings.json differs from HEAD only by what this script writes."""
    path = Path(repo) / ".claude" / "settings.json"
    if (
        not git(repo, "status", "--porcelain", "--", ".claude/settings.json").stdout.strip()
        or not path.is_file()
    ):
        return False
    head = git(repo, "show", "HEAD:.claude/settings.json")
    try:
        before = json.loads(head.stdout) if head.returncode == 0 else {}
        return apply(before, repo_layers(repo)) == json.loads(path.read_text())
    except ValueError:
        return False


def tracked(target):
    return (
        target.parent.is_dir()
        and git(target.parent, "ls-files", "--error-unmatch", target.name).returncode == 0
    )


def sync(target, names, check):
    managed = layer_settings(names)
    current = json.loads(target.read_text()) if target.exists() else {}
    new = apply(current, names)
    if new == current:
        print(f"sync-settings: {target} is up to date")
        return 0
    changed = sorted(k for k in managed if current.get(k) != new.get(k))
    if check:
        print(f"sync-settings: {target} needs: {', '.join(changed)}")
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    backup = target.with_name(target.name + ".bak")
    if target.exists() and not backup.exists() and not tracked(target):
        shutil.copy2(target, backup)
    target.write_text(json.dumps(new, indent=2) + "\n")
    print(f"sync-settings: {target} updated: {', '.join(changed)}")
    return 0


def main(argv):
    check = "--check" in argv
    args = [a for a in argv if a != "--check"]
    if args == ["--global"]:
        target = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "settings.json"
        return sync(target, ["global"], check)
    if len(args) == 1:
        repo = Path(args[0]).resolve()
        names = repo_layers(repo)
        if not layer_settings(names):
            print(f"sync-settings: no repo settings for layers {names or ['global']}")
            return 0
        return sync(repo / ".claude" / "settings.json", names, check)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
