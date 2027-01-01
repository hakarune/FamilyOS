#!/usr/bin/env python3
"""Copies videos and music from a USB drive into the toddler's media
folder. Called by familyos-media.

Drives are only mounted for the duration of one command, read-only, so a
parent can unplug the stick whenever no copy is running.
"""
import json
import os
import pwd
import grp
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager

from blockdev import DATA_LABEL, boot_disk, disks, human, run

MEDIA_DIR = "/home/toddler/media"
EXTENSIONS = {
    ".mp4", ".m4v", ".mkv", ".webm", ".avi", ".mov", ".mpg", ".mpeg", ".ogv",
    ".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wav",
}
MAX_FILES = 1000
MAX_DEPTH = 6
RESERVE = 50 * 1024 * 1024  # left free: without persistence this is RAM


def usb_volumes():
    boot, found = boot_disk(), []
    for disk in disks():
        if disk["name"] == boot or not (disk["rm"] or disk.get("tran") == "usb"):
            continue
        for dev in disk.get("children") or [disk]:
            if dev.get("fstype") and dev.get("label") != DATA_LABEL:
                found.append(dev)
    return found


@contextmanager
def mounted(dev):
    mnt = tempfile.mkdtemp(prefix="familyos-usb.")
    try:
        # The kernel's NTFS driver is called ntfs3; the image has no ntfs-3g.
        fstype = {"ntfs": "ntfs3"}.get(dev["fstype"], dev["fstype"])
        run("mount", "-t", fstype, "-o", "ro,nosuid,nodev,noexec", dev["name"], mnt)
        try:
            yield mnt
        finally:
            run("umount", mnt)
    finally:
        os.rmdir(mnt)


def media_files(root):
    found = []
    for folder, dirs, files in os.walk(root):
        depth = os.path.relpath(folder, root).count(os.sep)
        dirs[:] = [] if depth >= MAX_DEPTH else sorted(d for d in dirs if not d.startswith((".", "$")))
        for name in sorted(files):
            path = os.path.join(folder, name)
            if name.startswith(".") or os.path.splitext(name)[1].lower() not in EXTENSIONS:
                continue
            if os.path.isfile(path) and not os.path.islink(path):
                found.append({"path": os.path.relpath(path, root), "size": os.path.getsize(path)})
                if len(found) >= MAX_FILES:
                    return found
    return found


def drives():
    result = []
    for dev in usb_volumes():
        entry = {"device": dev["name"], "name": dev.get("label") or f"USB drive ({human(dev['size'])})"}
        try:
            with mounted(dev) as mnt:
                entry["files"] = media_files(mnt)
        except subprocess.CalledProcessError as exc:
            entry.update(files=[], error=(exc.stderr or "could not be read").strip())
        result.append(entry)
    return result


def free_name(name):
    stem, ext = os.path.splitext(name)
    candidate, n = name, 2
    while os.path.exists(os.path.join(MEDIA_DIR, candidate)):
        candidate, n = f"{stem} ({n}){ext}", n + 1
    return candidate


def add(device, paths):
    dev = next((d for d in usb_volumes() if d["name"] == device), None)
    if dev is None:
        sys.exit("That USB drive is no longer plugged in.")
    uid, gid = pwd.getpwnam("parent").pw_uid, grp.getgrnam("toddler").gr_gid
    with mounted(dev) as mnt:
        # Only paths this tool would itself have listed: rules out "..",
        # symlinks and non-media files in one check.
        sizes = {f["path"]: f["size"] for f in media_files(mnt)}
        if any(p not in sizes for p in paths):
            sys.exit("A selected file is no longer on the drive.")
        need, have = sum(sizes[p] for p in paths), shutil.disk_usage(MEDIA_DIR).free
        if need + RESERVE > have:
            sys.exit(f"Not enough space: {human(need)} selected, {human(max(0, have - RESERVE))} available.")
        for path in paths:
            # Leading dot: the launcher must not play a half-copied file.
            fd, tmp = tempfile.mkstemp(prefix=".adding-", dir=MEDIA_DIR)
            os.close(fd)
            try:
                shutil.copyfile(os.path.join(mnt, path), tmp)
                os.chown(tmp, uid, gid)
                os.chmod(tmp, 0o640)
                os.rename(tmp, os.path.join(MEDIA_DIR, free_name(os.path.basename(path))))
            except BaseException:
                os.unlink(tmp)
                raise
    run("sync")
    print(f"Added {len(paths)} file{'s' if len(paths) != 1 else ''}.")


def library():
    return sorted(
        f for f in os.listdir(MEDIA_DIR)
        if not f.startswith(".") and os.path.isfile(os.path.join(MEDIA_DIR, f))
    )


def remove(names):
    if any(n not in library() for n in names):
        sys.exit("That file is not in the media folder.")
    for name in names:
        os.unlink(os.path.join(MEDIA_DIR, name))
    print(f"Removed {len(names)} file{'s' if len(names) != 1 else ''}.")


def main():
    command, args = (sys.argv[1:2] or [""])[0], sys.argv[2:]
    if command == "list" and not args:
        print(json.dumps({
            "drives": drives(), "library": library(),
            "persistent": os.path.ismount(MEDIA_DIR),
        }))
    elif command == "add" and len(args) >= 2:
        add(args[0], args[1:])
    elif command == "remove" and args:
        remove(args)
    else:
        sys.exit("usage: media.py {list | add <device> <file>... | remove <file>...}")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"{exc.cmd[0]} failed: {(exc.stderr or '').strip()}")
    except OSError as exc:
        sys.exit(f"Could not copy: {exc.strerror or exc}")
