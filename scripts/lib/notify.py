"""Send an alert to the owner on Telegram, at most once a day for the same text.

Reads ~/.config/aic-loop/telegram.env:
    TELEGRAM_BOT_TOKEN=...
    TELEGRAM_CHAT_ID=...
"""

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import env

DAY = 86400
TIMEOUT = 20


def alert(text, now, state):
    """Send text, unless it was sent in the last 24 hours. An alert never raises: it runs when things fail."""
    sent = read_state(state)
    if now - sent.get(text, -DAY) < DAY:
        return False
    if not send(text):
        return False
    recent = {key: at for key, at in sent.items() if now - at < DAY}
    recent[text] = now
    try:
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps(recent))
    except OSError as error:
        print("cannot save the sent alerts: %s" % error, file=sys.stderr)
    return True


def send(text):
    path = Path.home() / ".config" / "aic-loop" / "telegram.env"
    config = read_config(path)
    token, chat = config.get("TELEGRAM_BOT_TOKEN"), config.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("no Telegram alert: set the token and the chat id in %s" % path, file=sys.stderr)
        return False
    body = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    try:
        with urllib.request.urlopen(
            "https://api.telegram.org/bot%s/sendMessage" % token, data=body, timeout=TIMEOUT
        ):
            return True
    except Exception as error:  # the message can hold the token, so show only the type
        print("Telegram alert failed: %s" % type(error).__name__, file=sys.stderr)
        return False


def read_config(path):
    try:
        matches = map(env.LINE.match, path.read_text().splitlines())
    except (OSError, ValueError):
        return {}
    return {match.group(1): match.group(2).strip("\"'") for match in matches if match}


def read_state(path):
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(state, dict):
        return {}
    return {text: at for text, at in state.items() if isinstance(at, (int, float))}
