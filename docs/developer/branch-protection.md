# Protect `master` on GitHub

The guard stops agents from pushing to `master`. It does not stop you, a
script, or another tool. GitHub branch protection stops everyone. Only a repo
admin can set it, so the user runs the command.

## Set it

**Order.** Set this after the repo has the `pre-commit` workflow on its base
branch (`python3 scripts/setup-repo.py <repo>` writes it, then merge it). A
required check that no workflow produces blocks every pull request.

Run this once for each repo, with your own repo name. It requires a pull
request and passing `lint` and `pre-commit / run` checks, and it blocks
force-push and deletion:

```sh
gh api -X PUT repos/adityaduggal/ai-coding/branches/master/protection --input - <<'EOF'
{
  "required_status_checks": {"strict": false, "contexts": ["lint", "pre-commit / run"]},
  "enforce_admins": false,
  "required_pull_request_reviews": {"required_approving_review_count": 0},
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
EOF
```

- `required_approving_review_count: 0` means a pull request is required but
  nobody has to approve it. You work alone, so this is the right level.
- `enforce_admins: false` lets you merge in an emergency, for example when CI is
  broken. Set it to `true` to remove that exception.
- `lint` is the job in `.github/workflows/ci.yml`. The security jobs run only
  for some layers, so they are not required here.
- `pre-commit / run` is the shared pre-commit check: the caller job `pre-commit`
  (`.github/workflows/pre-commit.yml`) and the job `run` of the reusable
  workflow in ai-coding. It runs the hooks on the files that the pull request
  changes. A local hook can be skipped with `--no-verify`. This check cannot,
  so a commit that skipped the hooks does not merge.

For a Frappe app, protect `version-N-hotfix` and `version-N` the same way. Change
the branch name in the URL.

## Set it with a ruleset (one command)

`scripts/gh-ruleset.py` applies the ruleset in `standards/ruleset.json`: a pull
request, passing `lint` and `pre-commit / run` checks, no force-push, no
deletion. The repo admin can
bypass it only through a pull request, so a direct push is rejected. Run it
again to update: it changes the ruleset with the same name.

```sh
python3 scripts/gh-ruleset.py --dry-run adityaduggal/ai-coding master   # show the JSON
python3 scripts/gh-ruleset.py adityaduggal/ai-coding master
python3 scripts/gh-ruleset.py <owner>/<app> version-13 version-13-hotfix
```

Use the ruleset or the branch protection above, not both.

## Check the name of the required check

GitHub names a check of a reusable workflow `<caller job id> / <called job id>`.
Look at the real name once, on a commit that has run the workflow, before you
require it:

```sh
gh api repos/adityaduggal/ai-coding/commits/master/check-runs --jq '.check_runs[].name'
```

The list must hold `pre-commit / run`. If the name differs, change it in
`standards/ruleset.json` and in the branch protection command above.

## Check it

```sh
gh api repos/adityaduggal/ai-coding/branches/master/protection --jq '{pr: .required_pull_request_reviews != null, checks: .required_status_checks.contexts}'
# Expected checks: ["lint", "pre-commit / run"]
```

## Remove it

```sh
gh api -X DELETE repos/adityaduggal/ai-coding/branches/master/protection
```

## Squash merge and branch cleanup

The repo should also allow only squash merges and delete the head branch after
a merge. Check both:

```sh
gh api repos/adityaduggal/ai-coding --jq '{squash: .allow_squash_merge, auto_delete: .delete_branch_on_merge}'
```
