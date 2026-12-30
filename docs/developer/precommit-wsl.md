# Pre-commit on WSL Ubuntu 20.04

For the Frappe v13 apps. The system Python is 3.8, and pre-commit-hooks v6 needs
3.9 or later. So uv runs pre-commit on its own Python.

## Install, once for each user

```sh
uv tool install pre-commit --python 3.12
pre-commit --version
```

## Set up, once for each clone

```sh
cd <app repo>
pre-commit install
```

It installs the `pre-commit` and the `commit-msg` hook, because the config of the
app names both in `default_install_hook_types`. In a repo without that line, add:

```sh
pre-commit install --hook-type commit-msg
```

## Node

| Tool | Node |
|---|---|
| `bench build` | node 14, from `NODE_VERSION` in `.env` and from `.nvmrc` |
| pre-commit JS hooks | the node that pre-commit keeps in its cache |

Each JS hook (prettier, eslint, commitlint) runs on a node inside
`~/.cache/pre-commit`. `nvm use` does not change it, so no switch is necessary
before `pre-commit run` or `git commit`. The first run downloads it.

Switch the shell to node 14 for bench:

```sh
cd <app repo>
nvm use          # reads .nvmrc
node -v          # v14.x
bench build
```

In the same shell, this works:

```sh
pre-commit run --files <file>
```

## Checked

On 2026-12-30, with pre-commit 4.7.0 and an empty cache, on a copy of
rigpl-erpnext `version-13`:

- `uv tool install pre-commit --python 3.12`, into a new tool directory
- `pre-commit run --files <js file>` under node 14 and node 24: the hooks passed
- `pre-commit install`, then `git commit` under node 14: `commitlint` passed

Not run: `bench build`.
