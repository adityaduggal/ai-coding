import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import winsize  # noqa: E402

GB = 1024**3


def data(free=100, temp=1, sense=True, disk=40):
    return {
        "free": free * GB,
        "used": 100 * GB,
        "storage_sense": sense,
        "folders": {"User temp": temp * GB, "System temp": 0},
        "wsl_disks": [{"name": "coding", "path": r"C:\wsl\ext4.vhdx", "size": disk * GB}],
    }


class FindingsTest(unittest.TestCase):
    def findings(self, linux_used=36 * GB, distro="coding", **change):
        return "\n".join(winsize.findings(data(**change), distro, linux_used))

    def test_clean_computer(self):
        self.assertEqual(self.findings(), "")

    def test_disk_almost_full(self):
        self.assertIn("19 GB free", self.findings(free=19))

    def test_big_temp_folder(self):
        text = self.findings(temp=3)
        self.assertIn("User temp: 3.0 GB", text)
        self.assertIn("cleanmgr", text)

    def test_storage_sense_off(self):
        text = self.findings(sense=False)
        self.assertIn("Storage Sense is off", text)
        self.assertIn("Settings > System > Storage", text)
        self.assertIn("docs/user/clean-windows.md", text)
        self.assertIn("docs/admin/clean-machine.md", text)

    def test_wsl_disk_much_bigger_than_its_files(self):
        text = self.findings(disk=76)
        self.assertIn("76.0 GB on Windows, but holds 36.0 GB", text)
        self.assertIn(r"C:\wsl\ext4.vhdx", text)
        self.assertIn("docs/admin/clean-machine.md", text)

    def test_guides_exist(self):
        for guide in (winsize.USER_GUIDE, winsize.ADMIN_GUIDE):
            self.assertTrue((ROOT / guide).is_file(), guide)

    def test_wsl_disk_of_another_distro_or_from_windows(self):
        self.assertEqual(self.findings(disk=76, distro="other"), "")
        self.assertEqual(self.findings(disk=76, distro=None, linux_used=None), "")

    def test_damaged_data(self):
        for broken in (
            {},
            {"folders": None, "wsl_disks": None, "free": None, "used": "x"},
            {"folders": {"User temp": None}, "wsl_disks": [None, {"name": None, "size": None}]},
        ):
            with self.subTest(broken):
                self.assertEqual(winsize.findings(broken, "coding", GB), [])
                self.assertEqual(winsize.sizes(broken), {})

    def test_powershell_shapes_of_a_list(self):
        disk = data(disk=76)["wsl_disks"][0]
        for shape in (disk, {"value": [disk], "Count": 1}):
            self.assertEqual(len(winsize.findings({"wsl_disks": shape}, "coding", GB)), 1)


class ReadTest(unittest.TestCase):
    def read(self, **run):
        with mock.patch.object(winsize.shutil, "which", return_value="powershell.exe"):
            with mock.patch.object(winsize.subprocess, "run", **run):
                return winsize.read()

    def test_no_powershell(self):
        with mock.patch.object(winsize.shutil, "which", return_value=None):
            self.assertIsNone(winsize.read())

    def test_slow_or_broken_powershell(self):
        self.assertIsNone(self.read(side_effect=subprocess.TimeoutExpired("x", 1)))
        self.assertIsNone(self.read(side_effect=OSError("no interop")))
        for output in (b"", b"error", b"[]"):
            self.assertIsNone(self.read(return_value=subprocess.CompletedProcess([], 0, stdout=output)))

    def test_reads_json(self):
        done = subprocess.CompletedProcess([], 0, stdout=b'{"free": 5}\r\n')
        self.assertEqual(self.read(return_value=done), {"free": 5})


if __name__ == "__main__":
    unittest.main()
