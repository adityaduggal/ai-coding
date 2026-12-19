import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import repos  # noqa: E402


class ReposTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.config = self.base / "repos.json"
        self.config.write_text(
            json.dumps(
                {
                    "repos": [
                        {"name": "app", "path": "~/nowhere/app", "base": "main"},
                        {"name": "tool", "path": str(self.base / "here"), "base": "main"},
                    ]
                }
            )
        )
        self.saved = {k: os.environ.get(k) for k in ("SYNC_REPOS_CONFIG", "CODE_ROOT")}
        os.environ["SYNC_REPOS_CONFIG"] = str(self.config)
        os.environ.pop("CODE_ROOT", None)

    def tearDown(self):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def local(self, data):
        (self.base / "repos.local.json").write_text(json.dumps(data))

    def paths(self):
        return {r["name"]: r["path"] for r in repos.load()}

    def test_without_an_override_the_path_is_expanded(self):
        self.assertEqual(self.paths()["app"], Path(os.path.expanduser("~/nowhere/app")))

    def test_paths_override_wins(self):
        self.local({"paths": {"app": str(self.base / "code" / "app")}})
        self.assertEqual(self.paths()["app"], self.base / "code" / "app")

    def test_code_root_fills_a_path_that_does_not_exist(self):
        (self.base / "here").mkdir()
        self.local({"code_root": str(self.base / "code")})
        self.assertEqual(self.paths()["app"], self.base / "code" / "app")
        self.assertEqual(self.paths()["tool"], self.base / "here")

    def test_code_root_environment_variable(self):
        os.environ["CODE_ROOT"] = str(self.base / "env")
        self.assertEqual(self.paths()["app"], self.base / "env" / "app")

    def test_a_bad_local_file_is_ignored(self):
        (self.base / "repos.local.json").write_text("{not json")
        self.assertEqual(self.paths()["app"], Path(os.path.expanduser("~/nowhere/app")))


if __name__ == "__main__":
    unittest.main()
