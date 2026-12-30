# Home Assistant: where things are

## Which folder is the configuration

The configuration folder holds `configuration.yaml`. In the Studio Code Server app it is
`/config`. Other apps, such as Terminal & SSH, get the same folder at `/homeassistant`, and
`/config` can be a link to it there.

## What is in the configuration folder

| Path | Content |
|---|---|
| `configuration.yaml` | The main file. It includes the other YAML files |
| `automations.yaml`, `scripts.yaml`, `scenes.yaml` | What the UI editors write |
| `secrets.yaml` | Passwords and tokens, read with `!secret`. Do not commit or share it |
| `custom_components/` | Integrations that are not part of Home Assistant |
| `www/` | Files that the web server gives to anyone as `/local/...`, without a login |
| `.storage/` | What the UI stores. Do not edit it by hand |
| `home-assistant_v2.db` | The history database. Do not open it in an editor |

## What to include in a workspace

Open the configuration folder. Exclude `.storage/`, `.cloud/`, `deps/`, `tts/` and the database
from the search and the file watcher.

## What the editor keeps

Studio Code Server keeps its extensions in `/data/vscode/extensions` and its settings in
`/data/vscode/User/settings.json`. `/data` is the storage of the app: a restart or an update keeps
it. Other files of the container, outside `/data` and the mapped folders, can be lost.

## Backup

**Settings > System > Backups**, or `ha backups new --name <name>`. Make a backup before a large
change. A backup holds `secrets.yaml`: keep it as private as the file.

## Check the configuration before a reload

Run `ha core check` in a terminal, or use **Developer tools > YAML > Check configuration**. Reload
or restart only when the check passes.
