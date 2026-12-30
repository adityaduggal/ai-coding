#!/usr/bin/env python3
"""Create a repo that follows the ai-coding rules, in one command (issue #177).

Usage:
    new-repo.py <name> --type tooling|home-assistant|frappe-app
                [--path FOLDER] [--owner LOGIN] [--adopt] [--apply]

Without --apply it is a dry run: it prints the steps and changes nothing. Each
step checks first and is skipped when it is done, so a second run changes
nothing. A folder that has files but no ai-coding.json needs --adopt; with
--adopt no existing file is overwritten. The steps are in docs/specs/new-repo.md.

--path defaults to CODE_ROOT/<name> (scripts/lib/repos.py), else the folder next
to ai-coding. --owner defaults to the gh login.

Exits 0 when the only check-env.py line left is the protected base branch (make
the first issue, then branch), 1 when any step or check failed, 2 on bad input.
Python 3.8, no third-party dependencies.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import repos  # noqa: E402

TEMPLATES = ROOT / "templates"
BASE = {"home-assistant": "main", "frappe-app": "version-13", "tooling": "master"}
AGENT_FILES = ["CLAUDE.md", "GEMINI.md", ".continue/rules/agents.md"]
INIT_FILES = ["ai-coding.json", ".env.example", ".nvmrc", ".gitignore"]
FIRST_COMMIT = "chore: add the ai-coding setup files"


def run(args, cwd=None):
    """Run a command. Returns (exit code, output). Tests replace this function."""
    try:
        result = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    except OSError as error:
        return 127, str(error)
    return result.returncode, (result.stdout + result.stderr).strip()


def script(name, *args):
    command = ["bash"] if name.endswith(".sh") else [sys.executable]
    return run(command + [(ROOT / "scripts" / name).as_posix(), *map(str, args)])


class NewRepo:
    def __init__(self, name, kind, path, owner, adopt, apply):
        self.name, self.kind, self.path, self.owner = name, kind, path, owner
        self.adopt, self.apply = adopt, apply
        self.base = BASE[kind]
        self.slug = "%s/%s" % (owner, name)
        self.errors = []
        self.check_env = []

    def act(self, line, action):
        """Do the action with --apply, else only say what it would do. An action returns (code, output)."""
        if not self.apply:
            return ["would %s" % line]
        code, output = action()
        if code != 0:
            self.errors.append("%s: %s" % (line, output.splitlines()[-1] if output else "exit %d" % code))
            return ["failed: %s" % self.errors[-1]]
        return [line]

    def git(self, *args):
        return run(["git", "-C", str(self.path), *args])

    def folder(self):
        if not self.path.is_dir():
            return self.act("create %s" % self.path, lambda: (self.path.mkdir(parents=True) or 0, ""))
        if any(self.path.iterdir()) and not (self.path / "ai-coding.json").exists() and not self.adopt:
            print(
                "new-repo: %s has files but no ai-coding.json: pass --adopt to keep them and set up the repo"
                % self.path,
                file=sys.stderr,
            )
            raise SystemExit(2)
        return []

    def git_init(self):
        if (self.path / ".git").exists():
            return []

        def init():
            # git init -b needs git 2.28. symbolic-ref sets the branch on older git too.
            code, output = run(["git", "init", "-q", str(self.path)])
            return (code, output) if code else self.git("symbolic-ref", "HEAD", "refs/heads/%s" % self.base)

        return self.act("git init on branch %s" % self.base, init)

    def github(self):
        lines = []
        if run(["gh", "repo", "view", self.slug, "--json", "name"])[0] != 0:
            lines += self.act(
                "create the private GitHub repo %s" % self.slug,
                lambda: run(["gh", "repo", "create", self.slug, "--private"]),
            )
        has_git = (self.path / ".git").exists()
        if not has_git or self.git("remote", "get-url", "origin")[0] != 0:
            url = "git@github.com:%s.git" % self.slug
            lines += self.act(
                "add the remote origin %s" % url, lambda: self.git("remote", "add", "origin", url)
            )
        return lines

    def template_files(self):
        folder = TEMPLATES / self.kind
        return (
            sorted(p.relative_to(folder) for p in folder.rglob("*") if p.is_file()) if folder.is_dir() else []
        )

    def templates(self):
        lines = []
        for rel in self.template_files():
            target = self.path / rel
            if target.exists():
                continue

            def copy(rel=rel, target=target):
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(TEMPLATES / self.kind / rel, target)
                return 0, ""

            lines += self.act("copy %s from templates/%s" % (rel.as_posix(), self.kind), copy)
        return lines

    def agent_files(self):
        """sync-agent-files.py overwrites its targets, so it runs only when the repo has none of them."""
        has_source = (self.path / "AGENTS.md").exists() or Path("AGENTS.md") in self.template_files()
        if not has_source or any((self.path / name).exists() for name in AGENT_FILES):
            return []
        return self.act(
            "write %s from AGENTS.md" % ", ".join(AGENT_FILES),
            lambda: script("sync-agent-files.py", self.path),
        )

    def manifest(self):
        if (self.path / "ai-coding.json").exists():
            return []
        return self.act(
            "write ai-coding.json and .env.example (env-sync.py --init)",
            lambda: script("env-sync.py", self.path, "--init", "--type", self.kind),
        )

    def gitignore(self):
        if not self.apply:
            return ["would write the managed .gitignore block (sync-gitignore.py)"]
        code, output = script("sync-gitignore.py", self.path)
        return [line for line in output.splitlines() if line.startswith(".gitignore:")]

    def has_commit(self):
        return (self.path / ".git").exists() and self.git("rev-parse", "--verify", "-q", "HEAD")[0] == 0

    def first_commit(self):
        """Commit only the files that new-repo writes. Files of an adopted folder go in through a PR, with the hooks on."""
        if self.has_commit():
            return []
        names = [rel.as_posix() for rel in self.template_files()] + AGENT_FILES + INIT_FILES

        def commit():
            present = [n for n in names if (self.path / n).exists()]
            code, output = self.git("add", "--", *present)
            return (code, output) if code else self.git("commit", "-q", "-m", FIRST_COMMIT)

        return self.act("commit the setup files on %s: %s" % (self.base, FIRST_COMMIT), commit)

    def push(self):
        if run(["gh", "api", "repos/%s/branches/%s" % (self.slug, self.base), "--jq", ".name"])[0] == 0:
            return []
        return self.act(
            "push %s to origin" % self.base, lambda: self.git("push", "-q", "-u", "origin", self.base)
        )

    def labels(self):
        return self.act("sync the labels (gh-labels-sync.sh)", lambda: script("gh-labels-sync.sh", self.slug))

    def ruleset(self):
        return self.act(
            "create or update the ruleset for %s (gh-ruleset.py)" % self.base,
            lambda: script("gh-ruleset.py", self.slug, self.base),
        )

    def delete_branch_on_merge(self):
        code, output = run(["gh", "api", "repos/%s" % self.slug, "--jq", ".delete_branch_on_merge"])
        if code == 0 and output.strip() == "true":
            return []
        return self.act(
            "set delete_branch_on_merge",
            lambda: run(
                ["gh", "api", "-X", "PATCH", "repos/%s" % self.slug, "-F", "delete_branch_on_merge=true"]
            ),
        )

    def repos_json(self):
        config = repos.config_file()
        data = json.loads(config.read_text())
        if any(r["name"] == self.name for r in data["repos"]):
            return []
        entry = {"name": self.name, "path": self.path.as_posix(), "base": self.base, "dependent": True}

        def write():
            rows = ",\n".join("\t\t" + json.dumps(r) for r in data["repos"] + [entry])
            config.write_text(
                '{\n\t"_doc": %s,\n\t"repos": [\n%s\n\t]\n}\n' % (json.dumps(data["_doc"]), rows)
            )
            return 0, ""

        return self.act("add %s to %s" % (self.name, config.name), write)

    def setup(self):
        if not self.apply:
            return ["would run setup-repo.py %s --type %s, then check-env.py" % (self.path, self.kind)]
        _, output = script("setup-repo.py", self.path, "--type", self.kind)
        lines = output.splitlines()
        self.check_env = [l for l in lines if l.startswith("check-env: ") and " is protected" not in l]
        return [l for l in lines if not l.startswith("setup-repo: ")]

    def steps(self):
        return [
            self.folder,
            self.git_init,
            self.github,
            self.templates,
            self.agent_files,
            self.manifest,
            self.gitignore,
            self.first_commit,
            self.push,
            self.labels,
            self.ruleset,
            self.delete_branch_on_merge,
            self.repos_json,
            self.setup,
        ]

    def main(self):
        for step in self.steps():
            for line in step():
                print("%s: %s" % (step.__name__, line))
        if not self.apply:
            print("new-repo: dry run, nothing changed. Add --apply to do the steps")
            return 0
        if self.errors or self.check_env:
            print(
                "new-repo: %d step(s) failed, %d check-env line(s) left"
                % (len(self.errors), len(self.check_env))
            )
            return 1
        print(
            "new-repo: check-env.py is clean, but for the branch: make the first issue, then branch from %s"
            % self.base
        )
        print(
            'gh issue create --repo %s --label priority:P2 --title "chore: first issue" --body "Branch <type>/<issue#>-<slug> from %s."'
            % (self.slug, self.base)
        )
        return 0


def default_path(name):
    code_root = os.environ.get("CODE_ROOT") or repos.local_overrides(repos.config_file()).get("code_root")
    return Path(os.path.expanduser(code_root)) / name if code_root else repos.main_checkout().parent / name


def gh_login():
    code, output = run(["gh", "api", "user", "--jq", ".login"])
    if code != 0 or not output.strip():
        print("new-repo: no gh login: run gh auth login, or pass --owner", file=sys.stderr)
        raise SystemExit(2)
    return output.strip()


def main(argv):
    parser = argparse.ArgumentParser(prog="new-repo.py", description=__doc__.split("\n")[0])
    parser.add_argument("name")
    parser.add_argument("--type", required=True, choices=sorted(BASE), dest="kind")
    parser.add_argument("--path")
    parser.add_argument("--owner")
    parser.add_argument("--adopt", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    path = Path(args.path).expanduser().resolve() if args.path else default_path(args.name)
    owner = args.owner or gh_login()
    return NewRepo(args.name, args.kind, path, owner, args.adopt, args.apply).main()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
