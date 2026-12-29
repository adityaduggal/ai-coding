#!/usr/bin/env python3
"""Keep <repo>/.env in step with <repo>/.env.example.

Usage:
    env-sync.py [repo] [--check]    add missing keys to .env, report extra keys
    env-sync.py [repo] --init [--type tooling|home-assistant] [--site SITE]
                                    write .env.example, .nvmrc and ai-coding.json from the repo
                                    (GH_REPO, remote, branch). Type tooling: manifest only.
                                    Type home-assistant: manifest (base branch main) and an
                                    .env.example with GH_REPO, GIT_REMOTE and BASE_BRANCH.
                                    SITE comes from --site, else a prompt on a terminal,
                                    else the default dev-rigpl-v12.

Sync: creates .env from the example when it is missing, appends each key that
is missing (with the example value, which you then review), keeps your own
values and extra keys, and adds `.env` to .gitignore. Prints one line for each
change, and nothing when .env is in step. --check changes nothing and exits 1
when it would change something.

Init: for an app that has no .env.example or ai-coding.json yet. It never overwrites one.
Values that depend on the machine (BENCH_PATH, SITE) are the v13 defaults,
and SITE is the one you give: edit them, then commit the file.

Python 3.8, no third-party dependencies.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import env  # noqa: E402

PAIR = re.compile(r"^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=(.*)$")
DEFAULTS = [
    ("BENCH_PATH", "~/v12"),
    ("SITE", "dev-rigpl-v12"),
    ("FRAPPE_MAJOR", "13"),
    ("PYTHON_VERSION", "3.8"),
    ("NODE_VERSION", "14.21"),
]


def pairs(text):
    return [(m.group(1), m.group(2).strip()) for m in map(PAIR.match, text.splitlines()) if m]


def git(repo, *args):
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else ""


def detect_remote(repo):
    """(remote name, owner/name) of the first GitHub remote, preferring upstream, then origin."""
    found = {}
    for line in git(repo, "remote", "-v").splitlines():
        parts = line.split()
        match = re.search(r"github\.com[:/](.+?)(?:\.git)?/?$", parts[1]) if len(parts) > 1 else None
        if match:
            found.setdefault(parts[0], match.group(1))
    for name in ["upstream", "origin"] + sorted(found):
        if name in found:
            return name, found[name]
    return "origin", "OWNER/NAME"


def ask_site(site):
    """SITE from --site, else a prompt on a terminal, else the default."""
    if site:
        return site
    default = dict(DEFAULTS)["SITE"]
    if sys.stdin.isatty():
        return input("SITE for this app's bench [%s]: " % default).strip() or default
    print("SITE not given: using %s. Pass --site <site> to set it" % default)
    return default


def init(repo, kind, site=None):
    """Write .env.example (frappe-app only) and ai-coding.json. Existing files stay."""
    remote, gh_repo = detect_remote(repo)
    branch = git(repo, "symbolic-ref", "--short", "HEAD")
    found = re.match(r"^version-(\d+)", branch)
    default_base = {"frappe-app": "version-13", "home-assistant": "main"}.get(kind, "master")
    base = found.group(0) if found else default_base
    manifest = {"type": kind, "base_branch": base, "protected_branches": [base], "parked_branches": {}}
    files = {}
    if kind == "frappe-app":
        manifest["protected_branches"] = [base, base + "-hotfix"]
        manifest["requirements"] = {"prod": "requirements.txt", "dev": "requirements-dev.txt"}
        site = ask_site(site) if not (repo / ".env.example").exists() else site
        values = dict(
            DEFAULTS,
            FRAPPE_MAJOR=found.group(1) if found else "13",
            GH_REPO=gh_repo,
            GIT_REMOTE=remote,
            BASE_BRANCH=base,
        )
        if site:
            values["SITE"] = site
        order = [k for k, _ in DEFAULTS] + ["GH_REPO", "GIT_REMOTE", "BASE_BRANCH"]
        files[".env.example"] = "".join("%s=%s\n" % (k, values[k]) for k in order)
        files[".nvmrc"] = values["NODE_VERSION"] + "\n"
    if kind == "home-assistant":
        # Names only for the secrets: a value never goes into the committed example (#175).
        files[".env.example"] = (
            "HA_URL=http://homeassistant.local:8123\nHA_TOKEN_READ=\nHA_TOKEN_ADMIN=\nHA_BACKUP_KEY=\n"
            "GDRIVE_ACCOUNT=\nGDRIVE_CLIENT_ID=\nGDRIVE_CLIENT_SECRET=\nGDRIVE_REFRESH_TOKEN=\nGDRIVE_FOLDER=\n"
            "GH_REPO=%s\nGIT_REMOTE=%s\nBASE_BRANCH=%s\n" % (gh_repo, remote, base)
        )
    files["ai-coding.json"] = json.dumps(manifest, indent=2) + "\n"
    missing = {name: text for name, text in files.items() if not (repo / name).exists()}
    if not missing:
        print("%s exist: edit them, or delete them to start again" % " and ".join(files))
        return 1
    for name, text in missing.items():
        (repo / name).write_text(text)
        print("created %s (review the values, then commit it)" % name)
    return 0


def sync(repo, check):
    example = repo / ".env.example"
    if not example.is_file():
        print(".env.example not found: run env-sync.py %s --init" % repo)
        return 1
    wanted = pairs(example.read_text())
    path = env.env_file(repo) or repo / ".env"
    existing = path.read_text() if path.is_file() else ""
    have = {k for k, _ in pairs(existing)}
    messages, additions = [], [(k, v) for k, v in wanted if k not in have]
    if not path.is_file():
        messages.append("created %s from .env.example" % path.name)
    for key, _ in additions:
        messages.append("added %s (example value, review it)" % key)
    known = {k for k, _ in wanted} | {"AI_CODING_SKIP"}  # the user's temporary skip: scripts/lib/skip.py
    for key in sorted(have - known):
        messages.append("extra key %s is not in .env.example" % key)
    ignore = repo / ".gitignore"
    ignored = ".env" in (ignore.read_text().splitlines() if ignore.is_file() else [])
    if not ignored:
        messages.append("added .env to .gitignore")
    if not check:
        if additions or not path.is_file():
            prefix = existing if not existing or existing.endswith("\n") else existing + "\n"
            path.write_text(prefix + "".join("%s=%s\n" % item for item in additions))
        if not ignored:
            text = ignore.read_text() if ignore.is_file() else ""
            ignore.write_text(text + ("" if not text or text.endswith("\n") else "\n") + ".env\n")
    for message in messages:
        print(message)
    changes = [m for m in messages if not m.startswith("extra key")]
    return 1 if check and changes else 0


def main(argv):
    args = [
        a
        for i, a in enumerate(argv[1:], 1)
        if not a.startswith("--") and argv[i - 1] not in ("--type", "--site")
    ]
    repo = Path(args[0] if args else ".").resolve()
    if "--init" in argv:
        kind = argv[argv.index("--type") + 1] if "--type" in argv else "frappe-app"
        return init(repo, kind, argv[argv.index("--site") + 1] if "--site" in argv else None)
    return sync(repo, "--check" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
