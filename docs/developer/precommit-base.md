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
