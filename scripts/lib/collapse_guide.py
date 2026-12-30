"""Collapsible user guides: each `##` section of a markdown text becomes a <details> block.

Standard library only, so that the file also runs inside a Frappe app and without Frappe.
The source is scripts/lib/collapse_guide.py in ai-coding. See docs/specs/collapse-guide.md.
"""

import html
import re

FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")


def split_sections(text, level):
    """[intro, section, ...], split at the headings of `level` that are not in a code fence."""
    marker = "#" * level + " "
    parts = [[]]
    fence = None
    for line in text.splitlines(True):
        found = FENCE.match(line)
        if fence:
            if found and found.group(1).startswith(fence) and not found.group(2).strip():
                fence = None
        elif found:
            fence = found.group(1)
        elif line.startswith(marker):
            parts.append([])
            line = line[len(marker) :]
        parts[-1].append(line)
    return ["".join(part) for part in parts]


def collapse(
    text,
    render=None,
    level=2,
    nest=True,
    section_id=None,
    heading_hook=None,
    escape=None,
):
    """The text with each section of `level` collapsed.

    render: markdown to HTML. Without it the bodies stay markdown.
    nest: also collapse the sections of the next level inside each section.
    section_id(title): written as data-guide-section.
    heading_hook(title, section_id): attributes of the <b> in the summary.
    escape: escape of the title.
    """
    escape = escape or (lambda title: html.escape(title, quote=False))

    def body_of(markdown):
        if render:
            return render(markdown) or ""
        return markdown.strip("\n")

    def join(parts):
        if render:
            return "".join(parts)
        return "\n\n".join(part for part in parts if part)

    def build(markdown, depth):
        intro, *sections = split_sections(markdown, depth)
        out = [body_of(intro)]
        for section in sections:
            title, _, body = section.partition("\n")
            title = title.rstrip("\r")
            ident = section_id(title) if section_id else None
            attrs = ' class="ml-3"' if depth > level else ""
            if ident is not None:
                attrs += ' data-guide-section="%s"' % ident
            style = heading_hook(title, ident) if heading_hook else ""
            summary = "<details%s><summary><b%s>%s</b></summary>" % (attrs, style, escape(title))
            content = build(body, depth + 1) if nest and depth == level else body_of(body)
            out.append(join([summary, content, "</details>"]))
        return join(out)

    result = build(text, level)
    return result if render else result + "\n"
