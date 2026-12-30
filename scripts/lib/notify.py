"""Send an alert to the owner on Telegram, at most once a day for the same text.

Reads ~/.config/aic-loop/telegram.env:
    TELEGRAM_BOT_TOKEN=...
    TELEGRAM_CHAT_ID=...
scripts/setup-telegram.py writes that file.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import env

DAY = 86400
TIMEOUT = 20
# In memory, for a full disk: without a state, the same alert would come on every run.
FALLBACK = Path("/dev/shm/aic-loop-alerts-%d.json" % getattr(os, "getuid", int)())  # Windows has no getuid


def tell_owner(text):
    """Print the text on stderr and send it."""
    text = "ai-coding loop: %s" % text
    print(text, file=sys.stderr)
    alert(text, int(time.time()), Path.home() / ".local" / "state" / "aic-loop" / "alerts.json")


def alert(text, now, state):
    """Send text, unless it was sent in the last 24 hours. An alert never raises: it runs when things fail."""
    sent = {**read_state(FALLBACK), **read_state(state)}
    if now - sent.get(text, -DAY) < DAY:
        return False
    if not send(text):
        return False
    recent = {key: at for key, at in sent.items() if now - at < DAY}
    recent[text] = now
    if not save_state(state, recent) and not save_state(FALLBACK, recent):
        print("cannot save the sent alerts in %s or %s" % (state, FALLBACK), file=sys.stderr)
    return True


def local_time(at):
    """Unix seconds, or a time of GitHub such as 2026-12-30T05:03:12Z, in the timezone of this machine."""
    if isinstance(at, str):
        at = datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    return time.strftime("%Y-%m-%d %H:%M %Z", time.localtime(at))


def config_path():
    return Path.home() / ".config" / "aic-loop" / "telegram.env"


def credentials():
    """The bot token and the chat id, or None when one is missing."""
    config = read_config(config_path())
    found = config.get("TELEGRAM_BOT_TOKEN"), config.get("TELEGRAM_CHAT_ID")
    return found if all(found) else None


def send(text):
    found = credentials()
    if not found:
        print(
            "no Telegram alert: run scripts/setup-telegram.py. It writes %s" % config_path(), file=sys.stderr
        )
        return False
    try:
        call(found[0], "sendMessage", chat_id=found[1], text=text)
        return True
    except Exception as error:  # the message can hold the token, so show only the type
        print("Telegram alert failed: %s" % type(error).__name__, file=sys.stderr)
        return False


def call(token, method, **fields):
    """The raw answer of the Telegram API. An error can hold the token: never print it."""
    body = urllib.parse.urlencode(fields).encode()
    url = "https://api.telegram.org/bot%s/%s" % (token, method)
    with urllib.request.urlopen(url, data=body, timeout=TIMEOUT) as answer:
        return answer.read()


def read_config(path):
    try:
        matches = map(env.LINE.match, path.read_text().splitlines())
    except (OSError, ValueError):
        return {}
    return {match.group(1): match.group(2).strip("\"'") for match in matches if match}


def save_state(path, sent):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(sent))
    except OSError:
        return False
    return True


def read_state(path):
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(state, dict):
        return {}
    return {text: at for text, at in state.items() if isinstance(at, (int, float))}
