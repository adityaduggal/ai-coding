"""Find what fills a Windows computer. Runs on Windows and in WSL. Reads only, changes nothing."""

import base64
import json
import shutil
import subprocess
from pathlib import Path

GB = 1024**3
MIN_FREE = 20 * GB
FOLDER_LIMIT = 2 * GB
# Space that a WSL disk file keeps after its files are gone.
WSL_WASTE = 20 * GB
USER_GUIDE = "docs/user/clean-windows.md"
ADMIN_GUIDE = "docs/admin/clean-machine.md"
SCRIPT = Path(__file__).resolve().parent.parent / "windows-sizes.ps1"
# The session start waits for this once a day. It takes about 1.5 seconds.
TIMEOUT = 8


def read():
    """The sizes from windows-sizes.ps1, or None when this machine has no Windows or it does not answer."""
    powershell = shutil.which("powershell.exe")
    if powershell is None:
        return None
    # Encoded, because PowerShell cannot open a script on the WSL disk under every policy.
    encoded = base64.b64encode(SCRIPT.read_text().encode("utf-16-le")).decode()
    try:
        result = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=TIMEOUT,
        )
        data = json.loads(result.stdout.decode("utf-8", errors="replace"))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return data if isinstance(data, dict) else None


def sizes(data):
    """{name: bytes} for the before and after picture."""
    found = {"Windows C: used": data["used"]} if is_size(data.get("used")) else {}
    found.update({"Windows " + name: size for name, size in folders(data).items()})
    found.update({"WSL disk " + disk["name"]: disk["size"] for disk in disks(data)})
    return found


def folders(data):
    found = data.get("folders")
    return {name: size for name, size in found.items() if is_size(size)} if isinstance(found, dict) else {}


def disks(data):
    """The complete WSL disks. PowerShell can give one item, or {"value": [...]}, in place of a list."""
    found = data.get("wsl_disks")
    if isinstance(found, dict):
        found = found.get("value", [found])
    if not isinstance(found, list):
        return []
    whole = [disk for disk in found if isinstance(disk, dict) and is_size(disk.get("size"))]
    return [disk for disk in whole if isinstance(disk.get("name"), str) and isinstance(disk.get("path"), str)]


def is_size(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def findings(data, distro, linux_used):
    """One line for each problem, with the fix. distro and linux_used are None on Windows itself."""
    lines = []
    if is_size(data.get("free")) and data["free"] < MIN_FREE:
        lines.append(
            "Windows drive C: only %.0f GB free. Open Settings > System > Storage" % (data["free"] / GB)
        )
    for name, size in folders(data).items():
        if size >= FOLDER_LIMIT:
            lines.append("Windows %s: %.1f GB. Run `cleanmgr` on Windows" % (name, size / GB))
    if data.get("storage_sense") is False:
        lines.append(
            "Windows Storage Sense is off, so old temp files stay. Turn it on: Settings > System > Storage > "
            "Storage Sense. Steps for a user: %s, for many computers: %s" % (USER_GUIDE, ADMIN_GUIDE)
        )
    for disk in disks(data):
        if disk["name"] == distro and disk["size"] - linux_used >= WSL_WASTE:
            text = "WSL disk %s: %.1f GB on Windows, but holds %.1f GB of files. Shrink it (%s): %s"
            lines.append(text % (distro, disk["size"] / GB, linux_used / GB, ADMIN_GUIDE, disk["path"]))
    return lines
