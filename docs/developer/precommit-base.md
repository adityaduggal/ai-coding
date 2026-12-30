# Pre-commit base

`standards/frappe/base/` holds the frappe `version-16` lint files, copied
without change. The Frappe overlays and the merge script (#16, #17) build an
app's real config from them.

| File | What it is |
|---|---|
| `.pre-commit-config.yaml` | pre-commit-hooks, ruff, prettier, eslint, commitlint |
| `ruff.toml` | The `[tool.ruff*]` sections of frappe's `pyproject.toml` |
| `.editorconfig` | Tabs |
| `.eslintrc` | ESLint rules |
| `SOURCE.md` | The frappe commit, its date, and a SHA-256 for each file |

Some upstream values only fit the frappe repo, for example `target-version = "py314"`,
`files: "frappe.*"` and the `island-tests` hook. They stay in the base. The
overlay or the merge script changes them.

Do not edit these files by hand. Edit an overlay instead.

To run the hooks on a machine, see [precommit-wsl.md](precommit-wsl.md).

## Check the files

```sh
python3 scripts/update-frappe-base.py --verify
```

It exits 1 and names each file that is missing or differs from `SOURCE.md`.
CI runs the same check in `tests/test_frappe_base.py`.

## Bump to a new frappe commit

```sh
python3 scripts/update-frappe-base.py <40-character commit sha>
git diff standards/frappe/base
```

The script uses `gh api`. Commit the new files and `SOURCE.md` together. Read
the diff for new upstream values that an overlay must change.

## Apply to an app

```sh
python3 scripts/apply-precommit.py <app path>           # write the files
python3 scripts/apply-precommit.py <app path> --check   # CI: exit 1 if a file differs
```

The script reads `FRAPPE_MAJOR` and `BASE_BRANCH` from the app `.env`. It merges
the base with `standards/frappe/v<FRAPPE_MAJOR>/overlay.json` and writes
`.pre-commit-config.yaml`, `.editorconfig`, `.eslintrc`, `.gitleaks.toml` and the
`[tool.ruff*]` sections of `pyproject.toml`. Other `pyproject.toml` sections stay.
It drops the frappe-only values (`files: "frappe.*"`, `island-tests`, `ci:`,
the commitlint `additional_dependencies`), sets the branch, and adds the gitleaks
hook. A second run writes no change. With no overlay for the major, only the base applies.

`overlay.json` keys: `ruff.target-version`, `ruff.extend-ignore` (codes added to
`ignore`), `precommit.default_language_version`.
