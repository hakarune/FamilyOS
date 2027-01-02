#!/usr/bin/env python3
"""Creates the familyos-data persistence partition. Called by familyos-storage.

Never erases anything. It only ever uses:
  - unallocated space after the last partition of the disk FamilyOS
    started from (the normal case: an ISO written to a larger USB stick);
  - or a completely blank disk: no partitions, no recognizable contents,
    and nothing but zeros at its start.
Each offer is recomputed at setup time, so a device that changed since
it was listed is refused.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

from blockdev import DATA_LABEL, SECTOR, SLOTS, boot_disk, data_partition, disks, human, run

ALIGN = 2048  # 1 MiB
MIN_BYTES = 256 * 1024 * 1024
# A stick with at least this much left after the two system slots keeps
# them free for updates. A smaller one (4 GB) has no room for both.
MIN_BESIDE_SLOTS = 1024**3
STATE_DIR = "/var/lib/familyos"
MEDIA_DIR = "/home/toddler/media"
# Must stay identical to iso-builder/live-build/persistence-media/persistence.conf
PERSISTENCE_CONF = f"{MEDIA_DIR} union\n{STATE_DIR} union\n"


def free_tail(table, disk_bytes):
    """(start, length) in sectors of the space after the last partition."""
    if table.get("label") != "dos" or table.get("sectorsize", SECTOR) != SECTOR:
        return None
    parts = table.get("partitions", [])
    if not parts or len(parts) >= 4:  # MBR holds four primary partitions
        return None
    end = max(p["start"] + p["size"] for p in parts)
    if disk_bytes >= SLOTS["b"][1] * SECTOR + MIN_BESIDE_SLOTS:
        end = max(end, SLOTS["b"][1])
    start = -(-end // ALIGN) * ALIGN
    # MBR addresses are 32-bit sector numbers.
    length = min(disk_bytes // SECTOR, 2**32 - 1) - start
    length -= length % ALIGN
    return (start, length) if length * SECTOR >= MIN_BYTES else None


def is_blank(disk):
    if disk.get("children") or disk.get("fstype") or disk.get("mountpoint"):
        return False
    if run("wipefs", "--noheadings", disk["name"]).strip():
        return False
    # A drive with a damaged partition table looks blank at the start but
    # may still hold recoverable files, so sample 500 places across it
    # (reading all of a big drive would take hours).
    block = 1024 * 1024
    with open(disk["name"], "rb") as f:
        for offset in range(0, disk["size"], max(block, disk["size"] // 500)):
            f.seek(offset)
            if f.read(block).strip(b"\0"):
                return False
    return True


def offers():
    boot, found = boot_disk(), []
    for disk in disks():
        if disk["ro"] or disk["size"] < MIN_BYTES:
            continue
        name = (disk.get("model") or "drive").strip()
        if disk["name"] == boot:
            table = json.loads(run("sfdisk", "--json", boot))["partitiontable"]
            tail = free_tail(table, disk["size"])
            if tail:
                found.append({
                    "device": boot, "kind": "free-space", "start": tail[0], "length": tail[1],
                    "text": f"Free space on the FamilyOS drive ({human(tail[1] * SECTOR)}, {name})",
                })
        elif is_blank(disk):
            found.append({
                "device": disk["name"], "kind": "blank",
                "text": f"Blank drive ({human(disk['size'])}, {name})",
            })
    return found


def add_partition(offer):
    """Appends one partition and returns its device node."""
    disk = offer["device"]
    before = {p["name"] for d in disks() if d["name"] == disk for p in d.get("children", [])}
    # --no-reread/--force: the disk is in use (we are running from it), so
    # the kernel can't re-read the whole table; partx adds just the new one.
    run(
        "sfdisk", "--append", "--no-reread", "--no-tell-kernel", "--force", disk,
        input=f"start={offer['start']}, size={offer['length']}, type=83\n",
    )
    number = len(json.loads(run("sfdisk", "--json", disk))["partitiontable"]["partitions"])
    run("partx", "--add", "--nr", str(number), disk)
    subprocess.run(["udevadm", "settle", "--timeout=10"], check=False)
    new = {p["name"] for d in disks() if d["name"] == disk for p in d.get("children", [])} - before
    if len(new) != 1:
        raise RuntimeError("the new partition did not appear")
    return new.pop()


def populate(device):
    """Writes persistence.conf and carries over this session's settings.

    live-boot mounts each `union` directory with <dir>/rw as its writable
    layer, so files placed there show up after the restart.
    """
    mnt = tempfile.mkdtemp(prefix="familyos-data.")
    try:
        run("mount", "-o", "nosuid,nodev,noexec", device, mnt)
        try:
            for src in (STATE_DIR, MEDIA_DIR):
                dst = mnt + src + "/rw"
                os.makedirs(os.path.dirname(dst))
                run("cp", "-a", src, dst)
                shutil.copystat(src, os.path.dirname(dst))
            # Last: live-boot ignores the partition until this exists.
            with open(mnt + "/persistence.conf", "w", encoding="utf-8") as f:
                f.write(PERSISTENCE_CONF)
            run("sync")
        finally:
            run("umount", mnt)
    finally:
        os.rmdir(mnt)


def setup(device):
    if data_partition():
        sys.exit("Storage is already set up. Restart now to use it.")
    offer = next((o for o in offers() if o["device"] == device), None)
    if offer is None:
        sys.exit("That drive has no free space that is safe to use.")
    target = device if offer["kind"] == "blank" else add_partition(offer)
    run("mkfs.ext4", "-q", "-F", "-L", DATA_LABEL, target)
    populate(target)
    print("Storage is ready. Restart now to start using it - changes made before restarting are not kept.")


def main():
    if sys.argv[1:] == ["list"]:
        active = os.path.ismount(STATE_DIR)
        print(json.dumps({
            "active": active,
            "created": active or bool(data_partition()),
            "offers": [] if active else offers(),
        }))
    elif len(sys.argv) == 3 and sys.argv[1] == "setup":
        setup(sys.argv[2])
    else:
        sys.exit("usage: storage.py {list | setup <device>}")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"{exc.cmd[0]} failed: {(exc.stderr or '').strip()}")
    except (OSError, RuntimeError) as exc:
        sys.exit(f"Storage setup failed: {exc}")
