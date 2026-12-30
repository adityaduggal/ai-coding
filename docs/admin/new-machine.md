# Set up a new machine

**For:** the administrator of a Linux or WSL computer that runs ai-coding.

## Before you start

Install these programs: `git`, `gh`, `python3`, Node with `nvm`, `uv`, `rtk` and Claude Code (`claude`). The managed Claude settings call `rtk`.

## Steps

1. Log in to GitHub:

   ```sh
   gh auth login -h github.com -p ssh
   ```

2. Get the repo. The folder must be `~/ai-coding`, because the settings use that path:

   ```sh
   gh repo clone adityaduggal/ai-coding ~/ai-coding
   ```

3. Log in to Claude:

   ```sh
   claude auth login
   ```

4. Install pre-commit. See [pre-commit on WSL](../developer/precommit-wsl.md).

   ```sh
   uv tool install pre-commit --python 3.12
   ```

5. Write the global settings, agents and skills:

   ```sh
   python3 ~/ai-coding/scripts/sync-settings.py --global
   python3 ~/ai-coding/scripts/sync-agents.py
   python3 ~/ai-coding/scripts/sync-skills.py --global --install
   ```

6. Set up the repo itself:

   ```sh
   python3 ~/ai-coding/scripts/setup-repo.py ~/ai-coding
   ```

7. [Set up Telegram](telegram.md).

## Check

Step 6 prints one `check-env:` line for each problem. A new clone is on `master`, so it reports `branch master is protected`. This is correct. Work starts on an issue branch. Fix each other line, then run step 6 again.

## Other repos

For a Frappe app, give the site of its bench:

```sh
python3 ~/ai-coding/scripts/setup-repo.py <repo> --site <site>
```

If your repos are in other folders, see "Session start sync" in [env-check.md](../developer/env-check.md). Settings are in [settings.md](../developer/settings.md).
