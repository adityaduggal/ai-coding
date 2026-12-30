#!/usr/bin/env python3
"""Link the skills each repo needs, by layer, from the skill stores.

The layers of a repo come from standards/layers.json (global, repo type,
type:version). standards/skills.json says which skills each layer gets. A skill
comes from the store, or from the skills/ folder of ai-coding (our own skills).

- --global: link the 'global' layer into ~/.claude/skills. Remove other links
  into a store there, so type skills stop loading in every session.
- <repo>: link the repo's type and version layers into each target dir
  (.claude/skills, .agents/skills). Add the links to .git/info/exclude, so the
  repo has no new tracked files. The global layer is not linked again.

For a repo it also writes the repo's git-ignored .claude/settings.local.json:
store skills outside the repo's layers get skillOverrides "off", and plugins
outside the repo's layers get enabledPlugins false (skillOverrides does not
cover plugin skills). Other keys and entries stay. It prints the tokens saved.

Our own skills always link into the main checkout of ai-coding, also when a
worktree runs the script, because a link into a worktree dangles when the
worktree goes. An own-skill link into a worktree, or a dangling one, is replaced
or removed.

Only symlinks into a store, or own-skill links, are created or removed. Real skill folders, such
as a skill committed to the repo, are never touched.

For a repo it also writes a post-checkout git hook, so that a new worktree gets
its links (docs/developer/layers.md). A hook that this script did not write stays.

Usage:
    sync-skills.py --global [--check] [--install]
    sync-skills.py <repo> [--check] [--install]

--check    change nothing, exit 1 when a link or an override is missing or extra
--install  first install each missing skill with 'npx skills add <source> --skill <name> -g -y'.
           The source comes from "sources" in standards/skills.json. Not with --check.
--hook   for SessionStart: print one line about what changed (stdout goes into the
         session context, so it must stay short), nothing when nothing changed. Exit 0.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import layers  # noqa: E402


def git_output(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout


def checkouts(root):
    """Return (main checkout, linked worktrees) of the repo at root. Without git: (root, [])."""
    try:
        common = Path(git_output(root, "rev-parse", "--git-common-dir").strip())
        listed = git_output(root, "worktree", "list", "--porcelain").splitlines()
    except (OSError, subprocess.CalledProcessError):
        return root, []
    main = (root / common).resolve().parent
    trees = [Path(line[len("worktree ") :]).resolve() for line in listed if line.startswith("worktree ")]
    return main, [tree for tree in trees if tree != main]


MAIN_CHECKOUT, WORKTREES = checkouts(Path(__file__).resolve().parent.parent)
OWN_SKILLS = MAIN_CHECKOUT / "skills"


HOOK_MARK = "# ai-coding: link skills (scripts/sync-skills.py)"


def install_hook(repo):
    """Write the post-checkout hook that links the skills. Return a line for the user when it cannot, else None.

    git sets GIT_DIR for hooks, and this script runs git -C on ai-coding, so the hook unsets it.
    """
    try:
        hooks = repo / git_output(repo, "rev-parse", "--git-path", "hooks").strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    if (
        subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath"], capture_output=True).returncode
        == 0
    ):
        return None  # other repos can share that folder
    path = hooks / "post-checkout"
    text = (
        "#!/bin/sh\n%s\n"
        "top=$(git rev-parse --show-toplevel)\n"
        "unset $(git rev-parse --local-env-vars)\n"
        '"%s" "%s" "$top" --hook\n'
        "exit 0\n"
    ) % (
        HOOK_MARK,
        Path(sys.executable).as_posix(),
        (MAIN_CHECKOUT / "scripts" / "sync-skills.py").as_posix(),
    )
    old = path.read_text(errors="replace") if path.is_file() else None
    if old is not None and HOOK_MARK not in old:
        return (
            "%s is not ours, so a new worktree gets no skill links. Add the call of sync-skills.py to it."
            % path
        )
    if old != text:
        hooks.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)
    return None


def load_token_report():
    spec = importlib.util.spec_from_file_location(
        "token_report", Path(__file__).resolve().parent / "token-report.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expand(path):
    return Path(os.path.expanduser(path))


def wanted_skills(config, layer_names):
    names = []
    for layer in layer_names:
        for skill in config["layers"].get(layer, []):
            if skill not in names:
                names.append(skill)
    return names


def desired_overrides(config, layer_names):
    """Return (skills_off, plugins_off, wanted_skill, wanted_plugin). Only names that some layer lists can be switched."""
    wanted_skill = set(wanted_skills(config, layer_names))
    wanted_plugin = {p for layer in layer_names for p in config.get("plugins", {}).get(layer, [])}
    every_skill = {s for skills in config["layers"].values() for s in skills}
    every_plugin = {p for plugins in config.get("plugins", {}).values() for p in plugins} | set(
        config.get("plugins_off_by_default", [])
    )
    return (
        sorted(every_skill - wanted_skill),
        sorted(every_plugin - wanted_plugin),
        wanted_skill,
        wanted_plugin,
    )


def plan_overrides(settings, skills_off, plugins_off, wanted_skill, wanted_plugin):
    """Return the new settings dict and the list of changes. Entries that no layer names are never touched."""
    new = json.loads(json.dumps(settings))
    changes = []
    overrides, plugins = new.get("skillOverrides", {}), new.get("enabledPlugins", {})
    for name in skills_off:
        if overrides.get(name) != "off":
            overrides[name] = "off"
            changes.append(f"switch off skill {name}")
    for name in plugins_off:
        if plugins.get(name) is not False:
            plugins[name] = False
            changes.append(f"switch off plugin {name}")
    for name in sorted(wanted_skill):
        if overrides.get(name) == "off":
            del overrides[name]
            changes.append(f"switch on skill {name}")
    for name in sorted(wanted_plugin):
        if plugins.get(name) is False:
            del plugins[name]
            changes.append(f"switch on plugin {name}")
    for key, value in (("skillOverrides", overrides), ("enabledPlugins", plugins)):
        if value:
            new[key] = value
        else:
            new.pop(key, None)
    return new, changes


def tokens_saved(report, repo, skills_off, plugins_off):
    """Tokens of the descriptions that the overrides switch off, as token-report counts them."""
    total = 0
    for target in (Path.home() / ".claude" / "skills", repo / ".claude" / "skills"):
        total += sum(
            report.description_tokens(target / s / "SKILL.md")
            for s in skills_off
            if (target / s / "SKILL.md").is_file()
        )
    installed = report.load_json(Path.home() / ".claude" / "plugins" / "installed_plugins.json").get(
        "plugins", {}
    )
    on = set(report.enabled_plugins(repo))
    for name in plugins_off:
        for install in installed.get(name, [])[:1]:
            if name in on:
                total += report.plugin_tokens(install["installPath"])
    return total


def find_skill(name, stores):
    """The folder of the skill in the first store that has it, or None."""
    return next((store / name for store in stores if (store / name).is_dir()), None)


def is_own_link(name, dest):
    """True for a link to our skill that points into a checkout of ai-coding, or nowhere."""
    if dest.parent.name != "skills" or dest.name != name:
        return False
    if any(root in dest.parents for root in [MAIN_CHECKOUT, *WORKTREES]):
        return True
    return not dest.exists() and (OWN_SKILLS / name).is_dir()


def is_link(entry):
    """True for a symlink, or on Windows for a junction."""
    return entry.is_symlink() or getattr(entry, "is_junction", lambda: False)()


def link_destination(entry):
    """Where a link points. Windows returns \\\\?\\ before the path of a link: strip it."""
    raw = os.readlink(entry)
    if raw.startswith("\\\\?\\UNC\\"):
        raw = "\\\\" + raw[len("\\\\?\\UNC\\") :]
    elif raw.startswith("\\\\?\\"):
        raw = raw[len("\\\\?\\") :]
    return (entry.parent / raw).resolve()


def store_links(target, stores):
    """Links in target that point into one of the stores, and own-skill links."""
    if not target.is_dir():
        return {}
    links = {}
    for entry in target.iterdir():
        if is_link(entry):
            dest = link_destination(entry)
            if any(store.resolve() in dest.parents for store in stores) or is_own_link(entry.name, dest):
                links[entry.name] = entry
    return links


def is_stale(link, stores):
    """True when the skill has a folder in a store and the link points elsewhere."""
    source = find_skill(link.name, stores)
    return source is not None and link.resolve() != source.resolve()


def plan(target, stores, skills):
    """Return (to_add, to_remove) for one target dir. A stale link is in both."""
    current = store_links(target, stores)
    stale = [name for name in current if name in skills and is_stale(current[name], stores)]
    to_add = [s for s in skills if (s not in current or s in stale) and find_skill(s, stores)]
    to_remove = [current[name] for name in current if name not in skills or name in stale]
    return to_add, to_remove


def install_missing(config, store, skills):
    """Run 'npx skills add' for each wanted skill that no store has. Return the skills it could not install."""
    failed = []
    for name in skills:
        if find_skill(name, [store, OWN_SKILLS]):
            continue
        source = config.get("sources", {}).get(name)
        npx = shutil.which("npx")
        if not source or not npx:
            failed.append(name)
            continue
        print(f"sync-skills: installing {name} from {source}")
        command = [npx, "--yes", "skills", "add", source, "--skill", name, "-g", "-y"]
        if subprocess.run(command).returncode != 0:
            failed.append(name)
    return failed


def exclude(repo, paths):
    try:
        git_dir = Path(git_output(repo, "rev-parse", "--git-common-dir").strip())
    except (OSError, subprocess.CalledProcessError):
        return  # not a git repo: there is nothing to hide from git
    if not git_dir.is_absolute():
        git_dir = (Path(repo) / git_dir).resolve()
    exclude_file = git_dir / "info" / "exclude"
    existing = exclude_file.read_text().splitlines() if exclude_file.exists() else []
    new = [p for p in paths if p not in existing]
    if new:
        exclude_file.parent.mkdir(parents=True, exist_ok=True)
        exclude_file.write_text("\n".join(existing + new) + "\n")


def sync(targets, stores, skills, check, repo=None):
    changes = []
    for target in targets:
        to_add, to_remove = plan(target, stores, skills)
        changes += [f"add {target / s}" for s in to_add] + [f"remove {link}" for link in to_remove]
        if check:
            continue
        target.mkdir(parents=True, exist_ok=True)
        for link in to_remove:
            link.unlink()
        for skill in to_add:
            (target / skill).symlink_to(find_skill(skill, stores))
        if repo is not None:
            exclude(repo, [f"/{target.relative_to(repo).as_posix()}/{s}" for s in skills])
    missing = [s for s in skills if not find_skill(s, stores)]
    return changes, missing


def sync_overrides(config, repo, layer_names, check):
    """Write skillOverrides and enabledPlugins into the repo's settings.local.json. Return (changes, tokens saved)."""
    skills_off, plugins_off, wanted_skill, wanted_plugin = desired_overrides(config, layer_names)
    path = repo / ".claude" / "settings.local.json"
    try:
        settings = json.loads(path.read_text()) if path.is_file() else {}
    except ValueError:
        print(f"sync-skills: {path} is not valid JSON. Fix it by hand.")
        return [], 0
    new, changes = plan_overrides(settings, skills_off, plugins_off, wanted_skill, wanted_plugin)
    saved = (
        tokens_saved(load_token_report(), repo, skills_off, plugins_off) if changes else 0
    )  # before the write: the write switches them off
    if changes and not check:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(new, indent=2) + "\n")
        exclude(repo, ["/.claude/settings.local.json"])
    return [f"{change} in {path}" for change in changes], saved


def main(argv):
    check = "--check" in argv
    hook = "--hook" in argv
    install = "--install" in argv and not check
    args = [a for a in argv if a not in ("--check", "--hook", "--install")]
    if len(args) != 1:
        print(__doc__)
        return 2

    config = layers.load("skills.json")
    store = expand(config["store"])
    if args[0] == "--global":
        targets, repo, layer_names = [expand(config["global_target"])], None, ["global"]
    else:
        repo = Path(args[0]).resolve()
        layer_names = [name for name in layers.resolve(repo) if name != "global"]
        targets = [repo / t for t in config["targets"]]

    if install:
        install_missing(config, store, wanted_skills(config, layer_names))
    changes, missing = sync(targets, [store, OWN_SKILLS], wanted_skills(config, layer_names), check, repo)
    saved = 0
    if repo is not None:
        override_changes, saved = sync_overrides(config, repo, ["global"] + layer_names, check)
        changes += override_changes
    notice = install_hook(repo) if repo is not None and not check else None
    if hook:
        if changes:
            print(
                f"sync-skills: {len(changes)} skill and plugin changes for layers {', '.join(layer_names) or 'none'}; saves about {saved} tokens per message"
            )
        return 0
    if saved:
        print(
            f"sync-skills: {'would save' if check else 'saves'} about {saved} tokens per message (estimate, chars / 4)"
        )
    if notice:
        print(f"sync-skills: {notice}")
    print(f"sync-skills: layers {', '.join(layer_names) or 'none'}")
    for change in changes:
        print(f"sync-skills: {'would ' if check else ''}{change}")
    for skill in missing:
        source = config.get("sources", {}).get(skill, "<source>")
        print(
            f"sync-skills: skill {skill} is not in {store}. Install it with: npx skills add {source} --skill {skill} -g -y"
        )
    return 1 if check and changes else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
