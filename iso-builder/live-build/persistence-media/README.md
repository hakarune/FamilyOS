# iso-builder/live-build/persistence-media

**The easy way:** boot FamilyOS from a USB stick larger than 2 GB, open
Parent Settings -> **Set Up Storage**, pick where to keep things, and
restart right away (changes made between setup and the restart are not
kept). It only ever uses free space on the boot stick or a completely
blank drive, so nothing is erased. See `parental-tools/lib/storage.py`.

The rest of this page is how it works, and how to do it by hand.

Phase 4 (ISO Mastering)/deployment territory, not something the
live-build chroot profiles in this repo can create themselves: a
physical partition or file is part of the boot medium (USB stick,
internal disk), not the squashfs image these profiles build.

To make `/home/toddler/media` (see `familyos-media` in
`parental-tools/`) AND `/var/lib/familyos` (the parent-curated
Allowed Websites list + generated browser homepage - see
`parental-tools/familyos-sites` and `launcher/browser_kiosk.py` - plus
the parent's choice of apps on the main screen, see
`parental-tools/familyos-apps`, and the parent's changed
password, see `parental-tools/lib/parent-password.sh`, and the volume
cap, see `parental-tools/lib/volume.sh`) actually survive
reboots,
either use **Set Up Storage**, or by hand:

1. Create a partition - on the FamilyOS stick, starting at 4 GiB or
   later, or **Update FamilyOS** has no room (or a loopback file, per live-boot's documented
   persistence mechanisms) labeled exactly `familyos-data` - this
   repo's `auto/config` passes `persistence-label=familyos-data` as a
   boot parameter specifically so ONLY a partition with this exact
   label is ever honored, not an arbitrary stray persistence-labeled
   partition left over from unrelated prior use of the same USB stick.
2. Format it as ext4 (FAT cannot keep the saved password hash
   root-only) and copy `persistence.conf` (this
   directory) onto it, unmodified.
3. Without this partition present, FamilyOS still boots and runs
   normally - `/home/toddler/media` is just an ordinary empty,
   wiped-every-reboot directory, and `/var/lib/familyos` resets to the
   build-time default site list (KidzSearch, BRAVE+, Starfall,
   Ducksters - see docs/default-websites.md) every boot,
   discarding any parent edits - like everything else, including the
   browser-visibility toggle resetting to its OFF default every boot.
   The parent password also returns to the public default.

**Forgot the parent password?** Delete `parent-password.hash` from the
`familyos-data` partition on another computer (or boot without the
partition); the image's default password applies again.

Tested in QEMU on 2027-01-01 with **Set Up Storage** on the boot stick:
media, password and volume cap survived a cold restart. Not yet tested
on real hardware.
