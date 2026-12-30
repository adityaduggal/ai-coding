#!/usr/bin/env python3
"""Set up the Telegram alerts on this machine: ask for the token, find the chat id, send a test.

Usage, in your own terminal:
    python3 scripts/setup-telegram.py

First make a bot: in Telegram open @BotFather, send /newbot and follow the steps.
The token is not shown and not printed. The script writes ~/.config/aic-loop/telegram.env
(mode 600) only after the test message arrived at Telegram.

It needs a terminal, so an agent cannot run it. Exit codes: 0 done, 1 stopped. Python 3.8.
"""

import getpass
import json
import os
import platform
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import notify  # noqa: E402

TOKEN = re.compile(r"\d+:[\w-]{30,}")


class Stopped(Exception):
    """The text says why and what to do."""


def main():
    if not sys.stdin.isatty():
        print("Run this in your own terminal: it asks for a secret.", file=sys.stderr)
        return 1
    try:
        setup()
        return 0
    except Stopped as reason:
        print("Stopped: %s" % reason)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Nothing was changed.")
    return 1


def setup():
    path = notify.config_path()
    if path.exists() and input("%s exists. Replace it? [y/N] " % path).strip().lower() != "y":
        raise Stopped("the old file stays")
    token = getpass.getpass("Bot token from @BotFather (not shown): ").strip()
    if not TOKEN.fullmatch(token):
        raise Stopped("this does not look like a token, such as 123456789:AA...")
    bot = ask(token, "getMe")["username"]
    input("In Telegram, open @%s and send it any message. Then press Enter here. " % bot)
    chat = choose(chats(ask(token, "getUpdates")))
    ask(token, "sendMessage", chat_id=chat, text="ai-coding: alerts work on %s" % platform.node())
    save(path, token, chat)
    print("Done. A test message is in Telegram, and the settings are in %s" % path)


def ask(token, method, **fields):
    try:
        return json.loads(notify.call(token, method, **fields))["result"]
    except Exception as error:  # the message can hold the token, so show only the type
        reason = "%s %s" % (type(error).__name__, getattr(error, "code", ""))
        raise Stopped("Telegram refused %s (%s). Check the token" % (method, reason.strip())) from None


def chats(updates):
    """The private chats that wrote to the bot: {chat id: name}. A group is left out: others read it."""
    found = {}
    for update in updates:
        chat = update.get("message", {}).get("chat", {})
        if chat.get("type") == "private":
            found[chat["id"]] = chat.get("username") or chat.get("first_name") or "no name"
    return found


def choose(found):
    if not found:
        raise Stopped("the bot has no message from you. Send one, then run this again")
    ids = list(found)
    # Anyone can write to a bot, so the owner checks the name.
    if len(ids) == 1:
        if input("The message is from %s. Is this you? [y/N] " % found[ids[0]]).strip().lower() != "y":
            raise Stopped("send a message to the bot yourself, then run this again")
        return ids[0]
    for number, chat in enumerate(ids, 1):
        print("%d. %s" % (number, found[chat]))
    answer = input("Which one is you? ").strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(ids):
        raise Stopped("no such number")
    return ids[int(answer) - 1]


def save(path, token, chat):
    """Write the file with mode 600 from the first byte."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    handle = os.open(str(temporary), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "w") as file:
        file.write("TELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID=%s\n" % (token, chat))
    temporary.replace(path)


if __name__ == "__main__":
    sys.exit(main())
