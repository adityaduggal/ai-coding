# Shared collapsible user guides (#196)

## Goal

One function makes each `##` section of a user guide a collapsed `<details>` block, for the
Frappe apps and the Home Assistant repos. A change to the logic is made once, in ai-coding.
Shared code reaches the repos by sync only: no package, no import from ai-coding at run time.

## Parts

| Part | What it does |
|---|---|
| `scripts/lib/collapse_guide.py` | `collapse(text, ...)`. Python 3.8, standard library only |
| `scripts/render-guide.py <src.md> <out.md>` | For a repo without Frappe |
| `templates/ha-help/ha-config-locations.md` | Home Assistant topics that are true on every HAOS |
| `scripts/sync-repos.py` | Copies the function into an app and reports an old copy |

## `collapse`

`collapse(text, render=None, level=2, nest=True, section_id=None, heading_hook=None, escape=None)`

| Parameter | Use |
|---|---|
| `render` | Markdown to HTML (`frappe.utils.md_to_html`). Without it the body stays markdown, with blank lines around each tag, so that GitHub and VS Code render it |
| `level` | The heading level that makes a section |
| `nest` | Also collapse the next level inside each section (`class="ml-3"`). rigpl-erpnext needs it, rohit-common does not |
| `section_id` | `title -> id`, written as `data-guide-section` |
| `heading_hook` | `(title, section_id) -> attributes` of the `<b>` of the summary |
| `escape` | Escape of the title. Frappe passes `escape_html`, whose output differs from `html.escape` for `'` |

A heading inside a fenced code block does not split the text. The apps split there today, so
this is the one change of behaviour.

`nest` and `escape` are additions to the design of the issue. Without them the output of the
two apps cannot stay the same.

## `render-guide.py`

The generated text is between `<!-- ai-coding:begin -->` and `<!-- ai-coding:end -->`. A new
output file gets both markers. In an existing file only that block changes. A file without both
markers is not changed, and the script exits 1.

## Sync

`standards/repos.json` names the copies of each repo: `"copies": {"<source>": "<target>"}`.

- `python3 scripts/sync-repos.py --copy-shared <repo> [checkout]` writes them, each with a
  "generated, do not edit" header. It refuses on the base branch.
- The session start reports a copy that differs from ai-coding. Leading tabs count as 4 spaces,
  so that an app that indents with tabs shows no drift.
- A repo without the target file has not started to use the function: no report.

haos-control needs no copy. It runs `render-guide.py` from ai-coding.

## Not in this issue

The changes in rigpl-erpnext, rohit-common and haos-control have their own issues.
