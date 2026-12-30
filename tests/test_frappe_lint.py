"""Tests for scripts/frappe-lint.py."""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "frappe-lint.py"


def app(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)


def lint(root, *files):
    done = subprocess.run([sys.executable, str(SCRIPT), *files], cwd=root, capture_output=True, text=True)
    return done.returncode, done.stdout


def test_clean_app_passes(tmp_path):
    app(
        tmp_path,
        {
            "shop/patches.txt": (
                "[pre_model_sync]\n"
                "# shop.patches.gone\n"
                'execute:frappe.delete_doc("DocType", "Old")\n'
                "frappe.patches.v13.not_ours\n"
                "shop.patches.v13.fix #2026-12-01\n"
                "shop.patches.pkg\n"
            ),
            "shop/patches/v13/fix.py": "",
            "shop/patches/pkg/__init__.py": "",
            "shop/www/__init__.py": "",
            "shop/www/about.py": "",
            "shop/templates/includes/row.html": "",
        },
    )
    assert lint(tmp_path) == (0, "")


def test_patch_line_without_module(tmp_path):
    app(tmp_path, {"shop/patches.txt": "shop.patches.fix\nshop.patches.gone #1\n", "shop/patches/fix.py": ""})
    code, out = lint(tmp_path)
    assert code == 1
    assert out == "shop/patches.txt:2: no module shop.patches.gone\n"


def test_patch_copy_with_version_suffix(tmp_path):
    app(
        tmp_path, {"shop/patches/fix.py": "", "shop/patches/fix_v2.py": "", "shop/patches/move_to_v13.py": ""}
    )
    code, out = lint(tmp_path)
    assert code == 1
    assert out.startswith("shop/patches/fix_v2.py: ")
    assert out.count("\n") == 1


def test_web_folder_without_init(tmp_path):
    app(
        tmp_path,
        {"shop/www/about.py": "", "shop/templates/__init__.py": "", "shop/templates/pages/cart.py": ""},
    )
    code, out = lint(tmp_path)
    assert code == 1
    assert "shop/www: no __init__.py" in out
    assert "shop/templates/pages: no __init__.py" in out


def test_only_given_files_are_checked(tmp_path):
    app(tmp_path, {"shop/www/about.py": "", "shop/patches.txt": "shop.patches.gone\n", "shop/api.py": ""})
    assert lint(tmp_path, "shop/api.py") == (0, "")
    assert lint(tmp_path, "shop/www/about.py")[0] == 1
    assert lint(tmp_path, "shop/patches.txt")[0] == 1


def doctype(*layout):
    """A made-up DocType. A layout item is (fieldtype, extra keys)."""
    fields = [{"fieldname": f"f{i}", "fieldtype": kind, **extra} for i, (kind, extra) in enumerate(layout)]
    order = [field["fieldname"] for field in fields]
    return json.dumps({"doctype": "DocType", "field_order": order, "fields": fields[::-1]})


DATA = ("Data", {})
COLUMN = ("Column Break", {})


def section(label, collapsible=1):
    return ("Section Break", {"label": label, "collapsible": collapsible})


def warnings(tmp_path, *layout):
    app(tmp_path, {"shop/doctype/a/a.json": doctype(*layout)})
    code, out = lint(tmp_path)
    assert code == 0
    return [line.split("warning: ")[1] for line in out.splitlines()]


def test_layout_warnings(tmp_path):
    found = warnings(tmp_path, section("Main", 0), DATA, DATA, DATA, DATA, COLUMN, DATA)
    assert found == ["section 'Main' is not collapsible", "section 'Main' has unbalanced columns: [4, 1]"]


def test_layout_skips_hidden_fields_and_full_width_sections(tmp_path):
    hidden = ("Data", {"hidden": 1})
    table = ("Table", {})
    layout = [section("A"), DATA, DATA, DATA, hidden, COLUMN, DATA]
    layout += [section("B"), table, DATA, DATA, DATA, COLUMN]
    layout += [("Tab Break", {"label": "T"}), DATA, DATA, DATA, DATA]
    assert warnings(tmp_path, *layout) == []
