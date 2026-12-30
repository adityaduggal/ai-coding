"""Tests for scripts/docs-index.py."""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "docs-index.py"


def run(root, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(root), *args], capture_output=True, text=True)


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_index_and_back_links(tmp_path):
    user = write(tmp_path, "docs/user/leave.md", "# Leave credit\n\nText\n")
    spec = write(tmp_path, "docs/designs/a/b.md", "---\ntitle: B\n---\n# Design B\n")
    plain = write(tmp_path, "docs/run-book.md", "No heading\n")
    plan = write(tmp_path, "docs/superpowers/plan.md", "# Plan\n")
    assert run(tmp_path).returncode == 0
    index = (tmp_path / "docs/index.md").read_text()
    assert "## Users\n\n- [Leave credit](user/leave.md)" in index
    assert "- [Design B](designs/a/b.md)" in index
    assert "## Other\n\n- [run book](run-book.md)" in index
    assert "Plan" not in index and plan.read_text() == "# Plan\n"
    assert user.read_text() == "[Docs index](../index.md) <!-- docs-index -->\n\n# Leave credit\n\nText\n"
    assert spec.read_text().startswith("---\ntitle: B\n---\n[Docs index](../../index.md) ")
    assert plain.read_text().startswith("[Docs index](index.md) ")
    assert run(tmp_path, "--check").returncode == 0


def test_check_writes_nothing_and_own_text_stays(tmp_path):
    write(tmp_path, "docs/index.md", "# Home\n\nWelcome.\n")
    page = write(tmp_path, "docs/ai/a.md", "# A\n")
    done = run(tmp_path, "--check")
    assert done.returncode == 1 and "stale: " in done.stdout
    assert page.read_text() == "# A\n"
    run(tmp_path)
    write(tmp_path, "docs/ai/c.md", "# C\n")
    run(tmp_path)
    index = (tmp_path / "docs/index.md").read_text()
    assert index.startswith("# Home\n\nWelcome.\n\n<!-- ai-coding:begin -->")
    assert index.count("<!-- ai-coding:begin -->") == 1 and "(ai/c.md)" in index


def test_app_guides_are_listed_and_not_changed(tmp_path):
    write(tmp_path, "docs/ai/a.md", "# A\n")
    guide = write(tmp_path, "shop/docs/user/cart.md", "# Cart guide\n")
    run(tmp_path)
    assert "- [Cart guide](../shop/docs/user/cart.md)" in (tmp_path / "docs/index.md").read_text()
    assert guide.read_text() == "# Cart guide\n"


def test_no_docs_folder(tmp_path):
    assert run(tmp_path).returncode == 2
