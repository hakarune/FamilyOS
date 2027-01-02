"""Block-device helpers shared by storage.py and media.py (run as root)."""
import json
import os
import subprocess

DATA_LABEL = "familyos-data"
LIVE_MEDIUM = "/run/live/medium"
SECTOR = 512

# Room for two systems at the start of the FamilyOS stick, as (first
# sector, sector after the last), so an update never writes over the system
# that is running - see update.py. The image itself lands in slot a. Sticks
# already in use depend on these numbers: never change them.
# The end of each slot is for its UEFI startup files.
SLOTS = {"a": (64, 2 * 1024**3 // SECTOR), "b": (2 * 1024**3 // SECTOR, 4 * 1024**3 // SECTOR)}
EFI_SECTORS = 64 * 1024**2 // SECTOR


def run(*cmd, **kw):
    return subprocess.run(cmd, check=True, text=True, capture_output=True, **kw).stdout


def disks():
    """Every real disk, with its partitions under "children"."""
    out = run(
        "lsblk", "--json", "--bytes", "--paths", "-o",
        "NAME,TYPE,SIZE,RO,RM,TRAN,LABEL,FSTYPE,MODEL,MOUNTPOINT",
    )
    return [d for d in json.loads(out)["blockdevices"] if d["type"] == "disk"]


def boot_disk():
    """The disk FamilyOS was started from, or None (e.g. a CD)."""
    try:
        source = os.path.realpath(run("findmnt", "-no", "SOURCE", LIVE_MEDIUM).strip())
    except subprocess.CalledProcessError:
        return None
    for disk in disks():
        if source in [disk["name"]] + [p["name"] for p in disk.get("children", [])]:
            return disk["name"]
    return None


def data_partition():
    for disk in disks():
        for dev in [disk] + disk.get("children", []):
            if dev.get("label") == DATA_LABEL:
                return dev["name"]
    return None


def human(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1000:
            return f"{size:.0f} {unit}"
        size /= 1000
    return f"{size:.1f} TB"
