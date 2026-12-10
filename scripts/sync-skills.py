#!/usr/bin/env python3
"""Link the skills each repo needs, by layer, from one skill store.

The layers of a repo come from standards/layers.json (global, repo type,
type:version). standards/skills.json says which skills each layer gets.

- --global: link the 'global' layer into ~/.claude/skills. Remove other links
  into the store there, so type skills stop loading in every session.
- <repo>: link the repo's type and version layers into each target dir
  (.claude/skills, .agents/skills). Add the links to .git/info/exclude, so the
  repo has no new tracked files. The global layer is not linked again.

Only symlinks into the store are created or removed. Real skill folders, such
as a skill committed to the repo, are never touched.

Usage:
	sync-skills.py --global [--check]
	sync-skills.py <repo> [--check]

--check  change nothing, exit 1 when a link is missing or extra
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import layers  # noqa: E402


def expand(path):
	return Path(os.path.expanduser(path))


def wanted_skills(config, layer_names):
	names = []
	for layer in layer_names:
		for skill in config["layers"].get(layer, []):
			if skill not in names:
				names.append(skill)
	return names


def store_links(target, store):
	"""Symlinks in target that point into the store."""
	if not target.is_dir():
		return {}
	links = {}
	for entry in target.iterdir():
		if entry.is_symlink():
			dest = (entry.parent / os.readlink(entry)).resolve()
			if store.resolve() in dest.parents:
				links[entry.name] = entry
	return links


def plan(target, store, skills):
	"""Return (to_add, to_remove) for one target dir."""
	current = store_links(target, store)
	to_add = [s for s in skills if s not in current and (store / s).is_dir()]
	to_remove = [current[name] for name in current if name not in skills]
	return to_add, to_remove


def exclude(repo, paths):
	out = subprocess.run(
		["git", "-C", str(repo), "rev-parse", "--git-common-dir"], capture_output=True, text=True, check=True
	).stdout.strip()
	git_dir = Path(out)
	if not git_dir.is_absolute():
		git_dir = (Path(repo) / git_dir).resolve()
	exclude_file = git_dir / "info" / "exclude"
	existing = exclude_file.read_text().splitlines() if exclude_file.exists() else []
	new = [p for p in paths if p not in existing]
	if new:
		exclude_file.parent.mkdir(parents=True, exist_ok=True)
		exclude_file.write_text("\n".join(existing + new) + "\n")


def sync(targets, store, skills, check, repo=None):
	changes = []
	for target in targets:
		to_add, to_remove = plan(target, store, skills)
		changes += [f"add {target / s}" for s in to_add] + [f"remove {link}" for link in to_remove]
		if check:
			continue
		target.mkdir(parents=True, exist_ok=True)
		for skill in to_add:
			(target / skill).symlink_to(store / skill)
		for link in to_remove:
			link.unlink()
		if repo is not None:
			exclude(repo, [f"/{target.relative_to(repo)}/{s}" for s in skills])
	missing = [s for s in skills if not (store / s).is_dir()]
	return changes, missing


def main(argv):
	check = "--check" in argv
	args = [a for a in argv if a != "--check"]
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

	changes, missing = sync(targets, store, wanted_skills(config, layer_names), check, repo)
	print(f"sync-skills: layers {', '.join(layer_names) or 'none'}")
	for change in changes:
		print(f"sync-skills: {'would ' if check else ''}{change}")
	for skill in missing:
		print(f"sync-skills: skill {skill} is not in {store}. Install it with: npx skills add <source> --skill {skill}")
	return 1 if check and changes else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
