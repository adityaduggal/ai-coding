# Reuse first

These rules apply to ai-coding. The apps link to them and do not copy them.

## Rule

Before you build a skill, a script, an action or a hook, search for an existing one. Never build a new skill when a better or a similar one exists. Prefer the repo with more stars.

```sh
python3 scripts/find-existing.py <keywords>
```

The script lists the repos for the keywords, most stars first, with the date of the last push. The `find-skills` skill searches the skill registries.

## How to choose

1. Most stars first. A repo with many stars has more users, more fixes and more review.
2. Then the last push. A popular repo that nobody has changed for a year is a weak base. Prefer a slightly smaller repo that is maintained.
3. Then the fit. It must do the job, not almost the job. Check the licence.
4. Adopt it. Pin it by release or commit (pre-commit `rev`, a vendored file with a `SOURCE.md`, a plugin version). Do not symlink across repos. Do not copy it by hand.
5. Write the candidates and the choice in the `Why` section of the spec: name, stars, and why you chose it or rejected it.

Build your own only when nothing fits. Keep it as small as the gap.

## Script before skill

If the same input always gives the same output, write a script, not a skill. See `rules/scripts-over-skills.md`.

## Write a skill

Use a guide under test: Anthropic [`skill-creator`](https://github.com/anthropics/skills/tree/main/skills/skill-creator) or superpowers [`writing-skills`](https://github.com/obra/superpowers/tree/main/skills/writing-skills). We write no guide of our own. Also:

- Say what to do on failure, and ask for confirmation before an action that cannot be undone.
- Use no local paths. Put a skill for one project in that project, not in the global scope.
- List the gotchas.
- Test the skill on a real task.

`scripts/agent-docs-lint.py` checks the hard rules (`docs/specs/skill-guidelines.md`).

## What enforces it

The guard asks before a new `SKILL.md` is created (rule `new-skill`). It shows these steps. The agent then searches, tells the user what it found, and the user decides. On an edit of a `SKILL.md`, rule `skill-guidelines` asks once per session.
