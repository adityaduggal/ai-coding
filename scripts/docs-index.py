#!/usr/bin/env python3
"""Link the docs of a repo: docs/index.md lists each page, each page links back.

Spec: docs/specs/docs-index.md.

Usage:
    docs-index.py [repo path] [--check]

--check writes nothing. Exit 0 up to date, 1 --check found a stale file, 2 no docs folder.
Python 3.8, no third-party dependencies.
"""

import os
import re
import sys
from pathlib import Path

BEGIN, END = "<!-- ai-coding:begin -->", "<!-- ai-coding:end -->"
MARK = "<!-- docs-index -->"
SECTIONS = [
    ("user", "Users"),
    ("sysadmin", "System administrators"),
    ("developer", "Developers"),
    ("designs", "Designs"),
    ("ai", "Agent reference"),
]
# superpowers: the skills write there. _templates and assets hold no pages.
SKIP = {"superpowers", "_templates", "assets"}
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)


def title(text, path):
    found = re.search(r"^# +(.+?)\s*$", FRONT_MATTER.sub("", text), re.M)
    return found[1] if found else path.stem.replace("-", " ").replace("_", " ")


def with_nav(text, link):
    """The page with one line back to the index, after its front matter."""
    head = FRONT_MATTER.match(text)
    head = head[0] if head else ""
    body = re.sub(r"^.*%s\n\n?" % MARK, "", text[len(head) :], flags=re.M)
    return "%s[Docs index](%s) %s\n\n%s" % (head, link, MARK, body.lstrip("\n"))


def folder_of(path):
    return path.split("/")[0] if "/" in path else ""


def index_block(pages):
    """pages: (path inside docs/, title), sorted by path."""
    names = dict(SECTIONS)
    order = [key for key, _ in SECTIONS]
    order += sorted({folder_of(p) for p, _ in pages if not p.startswith("../")} - set(order) - {""})
    lines = [BEGIN, "Made by `docs-index.py` of ai-coding. Do not edit this block."]
    for folder in order + [""]:
        found = [(p, t) for p, t in pages if not p.startswith("../") and folder_of(p) == folder]
        if folder == "user":
            found += [(p, t) for p, t in pages if p.startswith("../")]
        if found:
            lines += ["", "## %s" % (names.get(folder) or folder or "Other"), ""]
            lines += ["- [%s](%s)" % (t, p.replace(" ", "%20")) for p, t in found]
    return "\n".join(lines + [END])


def wanted(docs):
    """{file: text it must have}."""
    files, pages = {}, []
    for path in sorted(docs.rglob("*.md")):
        relative = path.relative_to(docs)
        if relative.as_posix() == "index.md" or SKIP & set(relative.parts[:-1]):
            continue
        text = path.read_text(encoding="utf-8")
        link = os.path.relpath(docs / "index.md", path.parent).replace(os.sep, "/")
        files[path] = with_nav(text, link)
        pages.append((relative.as_posix(), title(files[path].replace(MARK, ""), path)))
    # The guides that the app shows in Desk: listed, but a back link would break there.
    for path in sorted(docs.parent.glob("*/docs/user/*.md")):
        link = "../" + path.relative_to(docs.parent).as_posix()
        pages.append((link, title(path.read_text(encoding="utf-8"), path)))
    index = docs / "index.md"
    text = index.read_text(encoding="utf-8") if index.is_file() else "# Documentation\n"
    block = index_block(pages)
    if BEGIN in text and END in text:
        files[index] = text[: text.index(BEGIN)] + block + text[text.index(END) + len(END) :]
    else:
        files[index] = "%s\n\n%s\n" % (text.rstrip("\n"), block)
    return files


def main(argv):
    check = "--check" in argv
    paths = [a for a in argv if a != "--check"]
    docs = Path(paths[0] if paths else ".") / "docs"
    if not docs.is_dir():
        print("docs-index: no folder %s" % docs)
        return 2
    stale = [
        (path, text)
        for path, text in wanted(docs).items()
        if not path.is_file() or path.read_text(encoding="utf-8") != text
    ]
    for path, text in stale:
        print(("stale: %s" if check else "wrote: %s") % path)
        if not check:
            path.write_text(text, encoding="utf-8")
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
