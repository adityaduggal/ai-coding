import html
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import repos  # noqa: E402
from collapse_guide import collapse  # noqa: E402

RENDER_GUIDE = ROOT / "scripts" / "render-guide.py"
TEMPLATE = ROOT / "templates" / "ha-help" / "ha-config-locations.md"
BEGIN, END = "<!-- ai-coding:begin -->", "<!-- ai-coding:end -->"


def mark(text):
    """A renderer that shows where each body starts and ends."""
    return "[%s]" % text


class CollapseTest(unittest.TestCase):
    def test_each_level_2_section_is_collapsed(self):
        out = collapse("intro\n## A\nbody a\n## B\nbody b\n", render=mark)
        self.assertEqual(
            out,
            "[intro\n]<details><summary><b>A</b></summary>[body a\n]</details>"
            "<details><summary><b>B</b></summary>[body b\n]</details>",
        )

    def test_level_3_sections_nest(self):
        out = collapse("## A\nx\n### A1\ny\n", render=mark)
        self.assertEqual(
            out,
            "[]<details><summary><b>A</b></summary>[x\n]"
            '<details class="ml-3"><summary><b>A1</b></summary>[y\n]</details></details>',
        )

    def test_nest_false_keeps_level_3_in_the_body(self):
        out = collapse("## A\n### A1\ny\n", render=mark, nest=False)
        self.assertEqual(out, "[]<details><summary><b>A</b></summary>[### A1\ny\n]</details>")

    def test_heading_inside_a_code_fence_does_not_split(self):
        for fence in ("```", "~~~"):
            text = "## A\n%s sh\n## not a heading\n%s\n" % (fence, fence)
            self.assertEqual(collapse(text, render=mark).count("<details"), 1, fence)

    def test_longer_fence_is_not_closed_by_a_shorter_one(self):
        text = "````\n```\n## not a heading\n````\n## A\n"
        self.assertEqual(collapse(text, render=mark).count("<details"), 1)

    def test_empty_intro_and_renderer_that_returns_none(self):
        out = collapse("## A\n", render=lambda text: None)
        self.assertEqual(out, "<details><summary><b>A</b></summary></details>")

    def test_heading_at_the_end_without_newline(self):
        self.assertIn("<b>A</b>", collapse("## A", render=mark))

    def test_no_sections(self):
        self.assertEqual(collapse("only text\n", render=mark), "[only text\n]")

    def test_title_is_escaped(self):
        self.assertIn("<b>a &lt;b&gt; &amp; c</b>", collapse("## a <b> & c\n", render=mark))
        self.assertIn("<b>X</b>", collapse("## x\n", render=mark, escape=str.upper))

    def test_identity_renderer_keeps_markdown_between_blank_lines(self):
        out = collapse("intro\n\n## A\n\n- one\n\n### A1\n\ntwo\n")
        self.assertEqual(
            out,
            "intro\n\n<details><summary><b>A</b></summary>\n\n- one\n\n"
            '<details class="ml-3"><summary><b>A1</b></summary>\n\ntwo\n\n</details>\n\n'
            "</details>\n",
        )

    def test_section_id_and_heading_hook(self):
        out = collapse(
            "## Who Can\n",
            render=mark,
            section_id=lambda title: title.lower().replace(" ", "-"),
            heading_hook=lambda title, ident: ' class="text-danger"' if ident == "who-can" else "",
        )
        self.assertIn('<details data-guide-section="who-can">', out)
        self.assertIn('<b class="text-danger">Who Can</b>', out)


def rigpl_current(text, level=2):
    """rigpl_erpnext/utils/guide_utils.py before the swap, with `mark` for md_to_html."""
    intro, *sections = re.split(r"^{0} ".format("#" * level), text, flags=re.MULTILINE)
    out = [mark(intro)]
    for section in sections:
        title, body = section.split("\n", 1)
        content = rigpl_current(body, 3) if level == 2 else mark(body)
        out.append(
            "<details{0}><summary><b>{1}</b></summary>{2}</details>".format(
                ' class="ml-3"' if level == 3 else "", html.escape(title), content
            )
        )
    return "".join(out)


RED = {"who-can-attach-public-files-when-public-only-wins"}


def rohit_id(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def rohit_red(title, ident):
    return ' class="text-danger"' if ident in RED else ""


def rohit_current(text):
    """rohit_common/utils/guide_utils.py before the swap, with `mark` for md_to_html."""
    intro, *sections = re.split(r"^## ", text, flags=re.MULTILINE)
    out = [mark(intro)]
    for section in sections:
        title, body = section.split("\n", 1)
        ident = rohit_id(title)
        out.append(
            '<details data-guide-section="{0}"><summary><b{1}>{2}</b></summary>{3}</details>'.format(
                ident, rohit_red(title, ident), html.escape(title), mark(body)
            )
        )
    return "".join(out)


def guides(name, package):
    """The real guide files of an app on this machine. None on CI."""
    for repo in repos.load():
        if repo["name"] == name:
            return sorted((repo["path"] / package / "docs" / "user").glob("*.md"))
    return []


class RealGuidesTest(unittest.TestCase):
    def compare(self, files, current, **options):
        if not files:
            self.skipTest("the app is not on this machine")
        for path in files:
            text = path.read_text(encoding="utf-8")
            out = collapse(text, render=mark, escape=html.escape, **options)
            self.assertEqual(out, current(text), path.name)

    def test_rigpl_erpnext_output_is_unchanged(self):
        self.compare(guides("rigpl-erpnext", "rigpl_erpnext"), rigpl_current)

    def test_rohit_common_output_is_unchanged(self):
        self.compare(
            guides("rohit-common", "rohit_common"),
            rohit_current,
            nest=False,
            section_id=rohit_id,
            heading_hook=rohit_red,
        )


class RenderGuideTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src = Path(self.tmp.name) / "src.md"
        self.out = Path(self.tmp.name) / "out.md"
        self.src.write_text("# Help\n\n## A\n\nbody\n")

    def render(self):
        return subprocess.run(
            [sys.executable, str(RENDER_GUIDE), str(self.src), str(self.out)],
            capture_output=True,
            text=True,
        )

    def test_new_file_gets_the_block(self):
        self.assertEqual(self.render().returncode, 0)
        text = self.out.read_text()
        self.assertTrue(text.startswith(BEGIN + "\n# Help\n"))
        self.assertIn("<details><summary><b>A</b></summary>\n\nbody\n\n</details>\n", text)
        self.assertTrue(text.endswith(END + "\n"))

    def test_only_the_block_changes(self):
        self.out.write_text("before\n%s\nold\n%s\n## Own\n" % (BEGIN, END))
        self.assertEqual(self.render().returncode, 0)
        text = self.out.read_text()
        self.assertTrue(text.startswith("before\n" + BEGIN))
        self.assertTrue(text.endswith(END + "\n## Own\n"))
        self.assertNotIn("old", text)
        self.render()
        self.assertEqual(self.out.read_text(), text)

    def test_file_without_both_markers_is_not_changed(self):
        for content in ("mine\n", BEGIN + "\nmine\n", END + "\n" + BEGIN + "\n"):
            self.out.write_text(content)
            result = self.render()
            self.assertEqual(result.returncode, 1, content)
            self.assertEqual(self.out.read_text(), content)

    def test_template_renders_each_section_collapsed(self):
        self.src = TEMPLATE
        self.assertEqual(self.render().returncode, 0)
        sections = len(re.findall(r"^## ", TEMPLATE.read_text(), flags=re.MULTILINE))
        self.assertEqual(self.out.read_text().count("<details>"), sections)


if __name__ == "__main__":
    unittest.main()
