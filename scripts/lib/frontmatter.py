"""Read the frontmatter of a markdown file. Standard library only, no YAML parser."""

import re


def scalar(value):
    """Strip the block indicator (>, >-, |) or the quotes of a joined YAML value."""
    block = re.match(r"^[>|][+-]?\d?(\s+|$)", value)
    if block:
        return value[block.end() :]
    if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
        quote, value = value[0], value[1:-1]
        return value.replace("''", "'") if quote == "'" else re.sub(r'\\(["\\])', r"\1", value)
    return value


def frontmatter(path):
    """Return the frontmatter of a markdown file as {key: text}. Multi-line values are joined."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    fields, key = {}, None
    for line in text[3:end].splitlines():
        match = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if match:
            key = match.group(1)
            fields[key] = match.group(2).strip()
        elif key and line.strip():
            fields[key] += " " + line.strip()
    return {name: scalar(value) for name, value in fields.items()}
