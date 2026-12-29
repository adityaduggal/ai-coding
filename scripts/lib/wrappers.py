"""Take the wrappers off a simple command: `sudo timeout 60 env X=1 git push` runs `git push`.

A rule that looks at the start of a command must see the real command.
"""

import re

# Wrappers without options that matter here, and words of the shell itself.
PLAIN = {"rtk", "bypass", "command", "time", "nohup", "exec"}
KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{"}
# Wrappers with options, and the options that take a value.
WITH_OPTIONS = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t"},
    "env": {"-u", "-C", "-S"},
    "nice": {"-n"},
    "timeout": {"-k", "-s", "--kill-after", "--signal"},
}
SHELLS = {"bash", "sh", "zsh"}
UNITS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}


def strip(segment):
    """(the real command, the limit in seconds of the last timeout before it or None)."""
    rest, seconds = list(segment), None
    while rest:
        word = rest[0]
        if word in PLAIN or word in KEYWORDS or re.match(r"[A-Za-z_][A-Za-z0-9_]*=", word):
            rest = rest[1:]
        elif word in WITH_OPTIONS:
            rest = skip_options(rest[1:], WITH_OPTIONS[word])
            if word == "timeout" and rest:
                seconds, rest = duration(rest[0]), rest[1:]
        else:
            break
    return rest, seconds


def skip_options(words, with_value):
    while words and words[0].startswith("-"):
        words = words[2:] if words[0] in with_value else words[1:]
    return words


def duration(word):
    match = re.match(r"(\d+(?:\.\d+)?)([smhd]?)$", word)
    return float(match.group(1)) * UNITS[match.group(2)] if match else None


def shell_command(tokens):
    """The command text of `bash -c "text"`, or None."""
    if tokens and tokens[0] in SHELLS and "-c" in tokens[1:-1]:
        return tokens[tokens.index("-c") + 1]
    return None
