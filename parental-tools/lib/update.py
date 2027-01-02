#!/usr/bin/env python3
"""Updates FamilyOS from its public releases. Called by familyos-update.

  check      JSON: {"current", "latest", "size", "available", "ready", "kept"}
  install    downloads and installs the newest release; prints percentages

The running system is never touched. The stick has room for two systems
(SLOTS in blockdev.py): the new one goes into the slot that isn't running,
and is read back and compared with its published checksums. Only then is
the first sector rewritten to start it. Losing power, unplugging or
cancelling at any moment before that leaves the old system starting as it
always did; the settings and media partition is never written to.

  slot a   the original image as written to the stick, until the second
           update replaces it with the same layout as slot b
  slot b   a FAT partition with the BIOS boot loader (syslinux) and
           system-b/, then room for that system's UEFI startup files

Older computers (BIOS) start the partition marked active. Newer ones (UEFI)
start from the partition of type 0xEF. Both marks are in the partition
table, so that same single write switches both. Some UEFI computers see the
original image as a CD and start that instead; its menu then hands over to
the 0xEF partition (familyos.blend), so the write still decides.

A startup menu, shown when Esc is pressed (in BIOS mode, any key), can start
the previous system.

Downloads are trusted because they come over HTTPS from the project's own
GitHub releases, the same place the first image came from.
"""
import fcntl
import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

from blockdev import EFI_SECTORS, LIVE_MEDIUM, SECTOR, SLOTS, human, run

RELEASES = "https://github.com/hakarune/FamilyOS/releases"
MANIFEST = "familyos-update.json"  # made by iso-builder/scripts/release-files.py
RELEASE_FILE = "/etc/familyos-release"
NET_STATE = "/run/familyos-net-state"
STATE_DIR = "/var/lib/familyos"  # a mount point once storage is set up
LOCK = "/run/familyos-update.lock"
READY = "/run/familyos-update-ready"  # the version waiting for a restart
SYSLINUX = "/usr/lib/syslinux"
TABLE = 446  # where the partition table starts in the first sector
ENTRY = 16
IMAGE, FAT, EFI = 0x17, 0x0C, 0xEF  # partition types
TRIES = 12  # failed attempts in a row before giving up on a download

cancelled = threading.Event()


class UpdateError(Exception):
    pass


def current_version():
    try:
        with open(RELEASE_FILE, encoding="utf-8") as f:
            for line in f:
                if line.startswith("VERSION="):
                    return line.partition("=")[2].strip()
    except OSError:
        pass
    return "0"


def as_numbers(version):
    return [int(part) for part in version.split(".")]


def ready_version():
    try:
        with open(READY, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


# --- downloading ---------------------------------------------------------

def explain(exc):
    """A download error in words a parent can act on."""
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, ssl.SSLCertVerificationError):
        return ("Could not make a safe connection. This computer's clock may be wrong: "
                f"it says {time.strftime('%d %B %Y')}.")
    if isinstance(exc, urllib.error.HTTPError):
        return f"The download site answered with an error ({exc.code}). Try again later."
    return "Could not reach the download site. Check the internet connection and try again."


def fetch_manifest():
    try:
        with open(NET_STATE, encoding="utf-8") as f:
            online = f.read().strip() == "on"
    except OSError:
        online = False
    if not online:
        raise UpdateError("Press Internet: ON first, then look for updates.")
    try:
        with urllib.request.urlopen(f"{RELEASES}/latest/download/{MANIFEST}", timeout=30) as reply:
            data = json.loads(reply.read(1_000_000))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError("No updates have been published yet.") from exc
        raise UpdateError(explain(exc)) from exc
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise UpdateError(explain(exc)) from exc

    arch = run("dpkg", "--print-architecture").strip()
    try:
        version, options = data["version"], data["options"]
        files = data["files"][arch]
        names = [f["name"] for f in files]
        valid = (
            re.fullmatch(r"\d+(\.\d+)*", version)
            and re.fullmatch(r"[\w .,=/:-]+", options)
            and {"vmlinuz", "initrd.img", "efi.img"} < set(names)
            and all(re.fullmatch(r"[\w-]+(\.[\w-]+)*", n) for n in names)
            and all(re.fullmatch(r"[\w-]+(\.[\w-]+)*", f["asset"]) for f in files)
            and all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in files)
            and all(isinstance(f["size"], int) and f["size"] > 0 for f in files)
        )
    except (KeyError, TypeError) as exc:
        raise UpdateError("The published update can't be read.") from exc
    if not valid:
        raise UpdateError("The published update can't be read.")
    return version, options, files


def download(url, path, size, progress):
    """Downloads `size` bytes to `path`, continuing after interruptions."""
    done = failures = 0
    with open(path, "wb") as out:
        while done < size:
            if cancelled.is_set():
                raise UpdateError("Cancelled. Nothing was changed.")
            try:
                request = urllib.request.Request(url, headers={"Range": f"bytes={done}-"})
                with urllib.request.urlopen(request, timeout=30) as reply:
                    if reply.status != 206 and done:  # can't continue: start over
                        done = 0
                        out.seek(0)
                        out.truncate()
                    while done < size and not cancelled.is_set():
                        block = reply.read(min(1024 * 1024, size - done))
                        if not block:
                            raise ConnectionError("the download stopped early")
                        try:
                            out.write(block)
                        except OSError as exc:
                            raise UpdateError("The USB stick could not be written to.") from exc
                        done += len(block)
                        failures = 0
                        progress(len(block))
            except (OSError, http.client.HTTPException) as exc:
                failures += 1
                gone = isinstance(exc, urllib.error.HTTPError) and exc.code == 404
                if gone or failures >= TRIES:
                    raise UpdateError(explain(exc)) from exc
                cancelled.wait(5)
        out.flush()
        try:
            os.fsync(out.fileno())
        except OSError as exc:
            raise UpdateError("The USB stick could not be written to.") from exc


# --- the stick -----------------------------------------------------------

def entry(sector, index):
    """One partition table entry: (active, type, start, length)."""
    raw = sector[TABLE + index * ENTRY:][:ENTRY]
    return (raw[0] == 0x80, raw[4], int.from_bytes(raw[8:12], "little"),
            int.from_bytes(raw[12:16], "little"))


def read_first_sector(disk):
    with open(disk, "rb") as f:
        return f.read(SECTOR)


def write_first_sector(disk, sector):
    with open(disk, "r+b") as f:
        f.write(sector)
        f.flush()
        os.fsync(f.fileno())


def table_entry(active, kind, start, length):
    return (
        bytes([0x80 if active else 0]) + b"\xfe\xff\xff" + bytes([kind]) + b"\xfe\xff\xff"
        + start.to_bytes(4, "little") + length.to_bytes(4, "little")
    )


def find_entry(sector, kind, slot=None):
    """The index of the first entry of this type (within a slot), or None."""
    low, high = SLOTS[slot] if slot else (0, 2**32)
    return next(
        (i for i in range(4) if entry(sector, i)[1] == kind and low <= entry(sector, i)[2] < high),
        None,
    )


def partition_name(disk, index):
    return f"{disk}{'p' if disk[-1].isdigit() else ''}{index + 1}"


def find_slots():
    """(disk, index of the running system's partition, slot to install to).

    Refuses anything that isn't laid out exactly as expected.
    """
    unsuitable = UpdateError(
        "This FamilyOS can't be updated from here. It has to be started from a USB stick "
        "made by writing the FamilyOS image to it, 8 GB or larger."
    )
    try:
        source = os.path.realpath(run("findmnt", "-no", "SOURCE", LIVE_MEDIUM).strip())
        disk = run("lsblk", "-dnpo", "PKNAME", source).strip()
        size = int(run("blockdev", "--getsz", disk or source))
        if not disk or run("blockdev", "--getss", disk).strip() != str(SECTOR):
            raise unsuitable
    except subprocess.CalledProcessError as exc:
        raise unsuitable from exc
    sector = read_first_sector(disk)
    running = next((i for i in range(4) if partition_name(disk, i) == source), None)
    if running is None or sector[510:] != b"\x55\xaa" or size < SLOTS["b"][1]:
        raise unsuitable
    _, _, start, length = entry(sector, running)
    slot = next((s for s, (low, high) in SLOTS.items() if low <= start and start + length <= high), None)
    if slot is None:
        raise unsuitable
    other = "a" if slot == "b" else "b"
    slot_index(sector, other)
    return disk, running, other


def slot_index(sector, slot):
    """Which partition table entry the slot has, or can have."""
    low, high = SLOTS[slot]
    index = None
    for i in range(4):
        _, kind, first, length = entry(sector, i)
        if kind in (0, EFI) or length == 0 or first >= high or first + length <= low:
            continue
        # Only ever replaces an older FamilyOS.
        old_system = first + length <= high and (
            (kind == IMAGE and first == 64) or (kind == FAT and first == slot_start(slot))
        )
        if not old_system or index is not None:
            raise UpdateError(
                "The space for updates is used by something else. If storage was set up on this "
                "stick with an early FamilyOS, write the newest image to it once; after that, "
                "updates work."
            )
        index = i
    if index is None:
        index = find_entry(sector, 0)
        if index is None:
            raise UpdateError("The USB stick has no room for another partition.")
    return index


def slot_start(slot):
    return max(SLOTS[slot][0], 2048)


def efi_start(slot):
    return SLOTS[slot][1] - EFI_SECTORS


def delete_partition(disk, index):
    """Makes the kernel forget a partition. Just after start_running_system()
    it can be busy for a moment, because udev looks at it again.
    """
    for attempt in range(10):
        subprocess.run(["udevadm", "settle", "--timeout=10"], check=False)
        try:
            run("partx", "--delete", "--nr", str(index + 1), disk)
            return
        except subprocess.CalledProcessError:
            if attempt == 9:
                raise
            time.sleep(0.5)


def claim_slot(disk, slot):
    """Makes the slot one FAT partition. Returns its index in the table."""
    start, end = slot_start(slot), efi_start(slot)
    sector = read_first_sector(disk)
    index = slot_index(sector, slot)
    node = partition_name(disk, index)
    if os.path.exists(node):
        if run("lsblk", "-no", "MOUNTPOINT", node).strip():
            raise UpdateError("The space for updates is in use. Restart, then try again.")
        delete_partition(disk, index)
    # Keeps its startup mark, which is off: see start_running_system().
    raw = table_entry(entry(sector, index)[0], FAT, start, end - start)
    at = TABLE + index * ENTRY
    write_first_sector(disk, sector[:at] + raw + sector[at + ENTRY:])
    if slot == "a":
        # What makes the original image look like a CD is before the new
        # partition, so nothing else would erase it.
        with open(disk, "r+b") as f:
            f.seek(SLOTS["a"][0] * SECTOR)
            f.write(bytes((start - SLOTS["a"][0]) * SECTOR))
            f.flush()
            os.fsync(f.fileno())
    run("partx", "--add", "--nr", str(index + 1), disk)
    subprocess.run(["udevadm", "settle", "--timeout=10"], check=False)
    run("mkfs.fat", "-F", "32", "-h", str(start), "-n", f"FAMILYOS-{slot.upper()}", node)
    return index


def start_running_system(disk, running, slot):
    """Before the other slot is replaced, makes sure it isn't the one that
    starts: it is when the parent went back to the previous version, or
    hasn't restarted since the last update.
    """
    sector = read_first_sector(disk)
    low, high = SLOTS[slot]
    if not any(
        (active or kind == EFI) and low <= first < high
        for active, kind, first, _ in (entry(sector, i) for i in range(4))
    ):
        return
    if entry(sector, running)[1] != IMAGE:
        switch_to(disk, running, efi_entry(disk, efi_start("a" if slot == "b" else "b")))
        return
    # The original image: its first sector was kept when it was replaced.
    other = find_entry(sector, FAT, slot)
    original = b""
    if other is not None:
        mnt = tempfile.mkdtemp(prefix="familyos-update.")
        try:
            run("mount", "-t", "vfat", "-o", "ro", partition_name(disk, other), mnt)
            try:
                with open(f"{mnt}/syslinux/original.bin", "rb") as f:
                    original = f.read()
            finally:
                run("umount", mnt)
        finally:
            os.rmdir(mnt)
    if len(original) != SECTOR:
        raise UpdateError("The USB stick's startup code is damaged. Write FamilyOS to it again.")
    efi = find_entry(original, EFI)
    switch_to(
        disk, running,
        original[TABLE + efi * ENTRY:][:ENTRY] if efi is not None else None,
        original[:440],
    )


def efi_entry(disk, start):
    """A table entry for the UEFI startup files at `start`, if there are any."""
    found = subprocess.run(
        ["mdir", "-i", f"{disk}@@{start * SECTOR}", "::/EFI/BOOT"], check=False, capture_output=True
    ).returncode == 0
    return table_entry(False, EFI, start, EFI_SECTORS) if found else None


def switch_to(disk, index, efi, code=None):
    """The one write that changes which system starts. `efi` is the table
    entry for that system's UEFI startup files, or None.
    """
    sector = bytearray(read_first_sector(disk))
    if code is None:
        with open(f"{SYSLINUX}/mbr/mbr.bin", "rb") as f:
            code = f.read()
    if len(code) > 440:  # the disk's own ID follows
        raise UpdateError("The startup code doesn't fit.")
    sector[:440] = code.ljust(440, b"\0")
    for i in range(4):
        sector[TABLE + i * ENTRY] = 0x80 if i == index else 0
    at = find_entry(sector, EFI)
    if at is None and efi:
        at = find_entry(sector, 0)
        if at is None and os.path.exists("/sys/firmware/efi"):
            raise UpdateError("The USB stick has no room for another partition.")
    if at is not None:
        sector[TABLE + at * ENTRY:TABLE + (at + 1) * ENTRY] = efi or bytes(ENTRY)
    write_first_sector(disk, bytes(sector))


def write_efi(disk, slot, image, menu):
    """Puts the UEFI startup files, with this stick's own menu, at the end of
    the slot. Nothing uses them until switch_to().
    """
    with tempfile.TemporaryDirectory(prefix="familyos-update.") as tmp:
        shutil.copy(image, f"{tmp}/efi.img")
        with open(f"{tmp}/grub.cfg", "w", encoding="ascii") as f:
            f.write(menu)
        run("mcopy", "-o", "-i", f"{tmp}/efi.img", f"{tmp}/grub.cfg", "::/boot/grub/grub.cfg")
        with open(f"{tmp}/efi.img", "rb") as f:
            data = f.read()
    if len(data) > EFI_SECTORS * SECTOR:
        raise UpdateError("This update is too big for the space on the USB stick.")
    with open(disk, "r+b") as f:
        f.seek(efi_start(slot) * SECTOR)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        # Forget the copy in memory, to read back what the stick really has.
        os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
    with open(disk, "rb") as f:
        f.seek(efi_start(slot) * SECTOR)
        if f.read(len(data)) != data:
            raise UpdateError("The USB stick did not keep what was written to it. It may be wearing out.")


def grub_menu(slot, options, running_image):
    """The UEFI counterpart of boot_menu()."""
    with open("/proc/cmdline", encoding="ascii") as f:
        running = " ".join(
            word for word in f.read().split() if not word.startswith(("BOOT_IMAGE=", "initrd="))
        )
    other = "a" if slot == "b" else "b"
    label, folder = ("FAMILYOS", "live") if running_image else (f"FAMILYOS-{other.upper()}", f"system-{other}")
    return f"""\
# Nobody may edit the startup command line - see familyos.blend.
set superusers="nobody"
set timeout_style=hidden
set timeout=3

menuentry "FamilyOS" --unrestricted {{
	search --no-floppy --set=root --label FAMILYOS-{slot.upper()}
	linux /system-{slot}/vmlinuz {options} live-media-path=system-{slot}
	initrd /system-{slot}/initrd.img
}}

menuentry "Previous version (if the new one does not work)" --unrestricted {{
	search --no-floppy --set=root --label {label}
	linux /{folder}/vmlinuz {running}
	initrd /{folder}/initrd.img
}}
"""


def boot_menu(slot, options, previous):
    """Starts the new system at once unless a key is pressed first."""
    return f"""\
default menu.c32
prompt 0
# Nobody may edit the startup command line - see isolinux.cfg.
noescape 1
allowoptions 0
timeout 30
totaltimeout 300
menu hidden
menu title FamilyOS
menu autoboot Starting FamilyOS...

label familyos
	menu label FamilyOS
	menu default
	kernel /system-{slot}/vmlinuz
	append initrd=/system-{slot}/initrd.img {options} live-media-path=system-{slot}

label previous
	menu label Previous version (if the new one does not work)
	com32 chain.c32
	append {previous}
"""


def install():
    version, options, files = fetch_manifest()
    if ready_version() == version:
        raise UpdateError("The update is already installed. Restart to start using it.")
    if as_numbers(version) <= as_numbers(current_version()):
        raise UpdateError("FamilyOS is already up to date.")
    disk, running, slot = find_slots()
    total = sum(f["size"] for f in files)
    if total > (efi_start(slot) - slot_start(slot)) * SECTOR * 0.95:
        raise UpdateError("This update is too big for the space on the USB stick.")

    # Downloading counts for 90 of the 100 percent, checking for the rest.
    counted = {"bytes": 0, "shown": -1}

    def progress(count, weight=0.9):
        counted["bytes"] += count * weight
        percent = min(99, int(counted["bytes"] * 100 / total))
        if percent != counted["shown"]:
            counted["shown"] = percent
            print(percent, flush=True)

    progress(0)
    start_running_system(disk, running, slot)
    if os.path.exists(READY):
        os.remove(READY)
    old_start = read_first_sector(disk)
    index = claim_slot(disk, slot)
    node = partition_name(disk, index)
    mnt = tempfile.mkdtemp(prefix="familyos-update.")
    try:
        run("mount", "-t", "vfat", "-o", "nosuid,nodev,noexec", node, mnt)
        try:
            system = f"{mnt}/system-{slot}"
            os.mkdir(system)
            os.mkdir(f"{mnt}/syslinux")
            for name in ("menu", "chain", "libcom32", "libutil"):
                shutil.copy(f"{SYSLINUX}/modules/bios/{name}.c32", f"{mnt}/syslinux")
            # The original image's own startup code is replaced by
            # switch_to(), so starting it again needs a copy.
            running_image = entry(old_start, running)[1] == IMAGE
            if running_image:
                with open(f"{mnt}/syslinux/original.bin", "wb") as f:
                    f.write(old_start)
                previous = "boot file=/syslinux/original.bin"
            else:
                previous = f"boot {running + 1}"
            with open(f"{mnt}/syslinux/syslinux.cfg", "w", encoding="ascii") as f:
                f.write(boot_menu(slot, options, previous))
            for file in files:
                download(
                    f"{RELEASES}/download/v{version}/{file['asset']}",
                    f"{system}/{file['name']}", file["size"], progress,
                )
        finally:
            run("umount", mnt)
        run("syslinux", "--install", "--directory", "syslinux", node)

        # Mounted again, so this reads the stick and not memory.
        counted["bytes"] = total * 0.9
        run("mount", "-t", "vfat", "-o", "ro", node, mnt)
        try:
            for file in files:
                digest = hashlib.sha256()
                with open(f"{system}/{file['name']}", "rb") as f:
                    while block := f.read(1024 * 1024):
                        if cancelled.is_set():
                            raise UpdateError("Cancelled. Nothing was changed.")
                        digest.update(block)
                        progress(len(block), 0.1)
                if digest.hexdigest() != file["sha256"]:
                    raise UpdateError(
                        "The update was damaged on its way to the USB stick, so it was not used. "
                        "Try again. If this keeps happening, the stick may be wearing out."
                    )
            write_efi(
                disk, slot, f"{system}/efi.img", grub_menu(slot, options, running_image)
            )
        finally:
            run("umount", mnt)
    finally:
        os.rmdir(mnt)

    switch_to(disk, index, efi_entry(disk, efi_start(slot)))
    with open(READY, "w", encoding="utf-8") as f:
        f.write(version)
    print(100, flush=True)


def check():
    version, _, files = fetch_manifest()
    current = current_version()
    newer = as_numbers(version) > as_numbers(current)
    ready = ready_version() == version
    if newer and not ready:
        find_slots()  # says now, not after the parent agreed, if it can't work
    print(json.dumps({
        "current": "" if current == "0" else current,
        "latest": version,
        "size": human(sum(f["size"] for f in files)),
        "available": newer and not ready,
        "ready": ready,
        "kept": "Your password, settings, videos and music are kept."
                if os.path.ismount(STATE_DIR) else
                "Storage is not set up, so the password and settings start over after "
                "the restart, as they always do.",
    }))


def watch_for_cancel():
    for line in sys.stdin:
        if line.strip() == "cancel":
            cancelled.set()


def main():
    if sys.argv[1] == "check":
        check()
        return
    with open(LOCK, "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise UpdateError("An update is already running.") from exc
        threading.Thread(target=watch_for_cancel, daemon=True).start()
        install()


if __name__ == "__main__":
    try:
        main()
    except UpdateError as exc:
        sys.exit(str(exc))
    except subprocess.CalledProcessError as exc:
        sys.exit(f"The update did not finish, and nothing was changed. ({exc.cmd[0]}: "
                 f"{(exc.stderr or '').strip()})")
    except OSError as exc:
        sys.exit(f"The update did not finish, and nothing was changed. ({exc})")
