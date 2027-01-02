#!/usr/bin/env python3
"""Prepares a build's files for publishing as a FamilyOS release.

  release-files.py collect <arch> <live-sdk build dir> <iso> <out dir>
      Names one version's files for publishing and describes them in
      <out dir>/<arch>.json.
  release-files.py manifest <version> <dir>
      Joins every <arch>.json in <dir> into familyos-update.json, which
      parental-tools/lib/update.py reads, and writes SHA256SUMS.
"""
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

GIB = 1024**3


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def collect(arch, build, iso, out):
    build, out = Path(build), Path(out)
    out.mkdir(parents=True, exist_ok=True)

    # The installed system starts with the same options as the image. An
    # update brings its own, since they can change between versions.
    config = (build / "binary/isolinux/isolinux.cfg").read_text()
    options = re.search(r"^\s*append\s+initrd=\S+\s+(.+?)\s*$", config, re.M)[1]

    files = []
    for path in [build / "efi.img", *sorted((build / "binary/live").iterdir())]:
        if path.name in ("vmlinuz", "initrd.img", "efi.img") or path.suffix == ".squashfs":
            asset = f"familyos-{arch}-{path.name}"
            shutil.copy(path, out / asset)
            files.append({
                "name": path.name, "asset": asset,
                "size": path.stat().st_size, "sha256": sha256(path),
            })
    names = {f["name"] for f in files}
    if not {"vmlinuz", "initrd.img", "efi.img", "filesystem.squashfs"} <= names:
        sys.exit(f"missing files, found only {sorted(names)}")
    # Limits: SLOTS in parental-tools/lib/blockdev.py, and GitHub's 2 GiB a file.
    for size in (sum(f["size"] for f in files), Path(iso).stat().st_size):
        if size > 1.9 * GIB:
            sys.exit(f"too big for an update: {size} bytes")
    shutil.copy(iso, out / f"familyos-{arch}.iso")
    (out / f"{arch}.json").write_text(json.dumps({"options": options, "files": files}))


def manifest(version, folder):
    folder = Path(folder)
    parts = {p.stem: json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))}
    if set(parts) != {"amd64", "i386"}:
        sys.exit(f"expected both versions, found {sorted(parts)}")
    options = {part["options"] for part in parts.values()}
    if len(options) != 1:
        sys.exit("the two versions start with different options")
    for arch in parts:
        (folder / f"{arch}.json").unlink()
    (folder / "familyos-update.json").write_text(json.dumps({
        "version": version,
        "options": options.pop(),
        "files": {arch: part["files"] for arch, part in parts.items()},
    }, indent=1) + "\n")
    sums = [f"{sha256(p)}  {p.name}\n" for p in sorted(folder.iterdir()) if p.name != "SHA256SUMS"]
    (folder / "SHA256SUMS").write_text("".join(sums))


if __name__ == "__main__":
    {"collect": collect, "manifest": manifest}[sys.argv[1]](*sys.argv[2:])
