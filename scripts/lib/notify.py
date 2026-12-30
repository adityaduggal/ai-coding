"""Build and send a message to the owner on Telegram, at most once a day for the same alert.

A message is Telegram HTML: compose() builds it and escapes the text. send() adds the time.

Reads ~/.config/aic-loop/telegram.env:
    TELEGRAM_BOT_TOKEN=...
    TELEGRAM_CHAT_ID=...
scripts/setup-telegram.py writes that file.
"""

import html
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


KINDS = {
    "done": ("✅", "Work done"),
    "input": ("⏳", "Waiting for your input"),
    "permission": ("🔐", "Waits for a permission"),
    "approval": ("👍", "Approval accepted"),
    "merged": ("🔀", "Merged"),
    "waits": ("👀", "Waits for your merge"),
    "stopped": ("⚠️", "Stopped or refused"),
}


class Html(str):
    """A part of a message that is HTML already. compose() does not escape it."""


def link(url, text):
    return Html('<a href="%s">%s</a>' % (html.escape(url), html.escape(text)))


def joined(*parts):
    """One line out of texts and links."""
    return Html("".join(escaped(part) for part in parts))


def escaped(text):
    return text if isinstance(text, Html) else html.escape(str(text), quote=False)


def compose(kind, facts=(), headline=None):
    """The headline of the kind, then one fact on each line."""
    emoji, words = KINDS[kind]
    first = "%s <b>%s</b>" % (emoji, escaped(headline or words))
    return Html("\n".join([first] + [escaped(fact) for fact in facts]))


def number_link(slug, part, number):
    """#N as a link. slug is owner/repo, part is issues or pull."""
    return link("https://github.com/%s/%s/%d" % (slug, part, number), "#%d" % number)


def tell_owner(text, kind="stopped", facts=None):
    """Print the text on stderr and send it. facts replace the text in the message, to add links."""
    print("ai-coding loop: %s" % text, file=sys.stderr)
    message = compose(kind, ["📦 ai-coding loop"] + (facts or [text]))
    alert(message, int(time.time()), Path.home() / ".local" / "state" / "aic-loop" / "alerts.json")


def waits_for_owner(slug, number):
    """One message with the link of a pull request that only the owner merges. slug is owner/repo."""
    if not credentials():
        return
    facts = [joined("📦 ", slug.split("/")[-1], " · PR ", number_link(slug, "pull", number))]
    state = Path.home() / ".local" / "state" / "aic-loop" / "alerts.json"
    alert(compose("waits", facts), int(time.time()), state)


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


def clock(at):
    """Such as 13:15 IST."""
    return time.strftime("%H:%M %Z", time.localtime(at))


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
    stamped = "%s\n🕐 %s" % (text, clock(time.time()))
    try:
        call(
            found[0],
            "sendMessage",
            chat_id=found[1],
            text=stamped,
            parse_mode="HTML",
            disable_web_page_preview="true",
        )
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
