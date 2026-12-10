# Source of the base files

Copied without change from frappe/frappe, branch version-16.

commit: 314dec450f578db4f4cd1987b152563648b32010
date: 2026-12-09

| File | SHA-256 |
|---|---|
| .editorconfig | 166781bbf1b00bc87bcd6ceff068fcb83a97a1e98e3ec84dc5db311c676f6cb2 |
| .eslintrc | 129450a54611e9bcee30620985fa018826c333e58b998c9b41251d88291762b0 |
| .pre-commit-config.yaml | 728abdc46807bd7e1b3ea4e107cfbeaa48055a57d9a67ad9c0a4d6021298cccd |
| ruff.toml | 07d24f68e8a72d62c5e3f43a002378d8a29e8fbbcc9c000169f80f0ea14d281d |

`ruff.toml` is the `[tool.ruff*]` sections of `pyproject.toml`.
Update with `python3 scripts/update-frappe-base.py <commit sha>`. Do not edit these files by hand.
