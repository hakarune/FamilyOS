#!/bin/sh
# Builds /efi.img: the small FAT filesystem that UEFI computers start from.
# Runs inside the image being built; familyos.blend puts the result on the
# ISO as its own partition.
#
# Uses the boot loaders Debian has had signed, so Secure Boot can stay on.
# They are only downloaded and unpacked, not installed: FamilyOS itself has
# no use for them. gcd*.efi is the variant for removable media, which looks
# for /boot/grub/grub.cfg next to itself.
#
# /efi-grub.cfg: the menu, written by familyos.blend.
set -e

work=/efi-work
mkdir -p "$work/root"
chown _apt "$work" 2>/dev/null || true
cd "$work"

packages="shim-signed:i386 grub-efi-ia32-signed:i386"
if [ "$(dpkg --print-architecture)" = amd64 ]; then
    # 64-bit computers with 32-bit UEFI exist too (small laptops and tablets
    # from around 2014), so the amd64 image carries both.
    packages="$packages shim-signed:amd64 grub-efi-amd64-signed:amd64"
    dpkg --add-architecture i386
    apt-get update
fi
# shellcheck disable=SC2086
apt-get download $packages
for deb in *.deb; do
    dpkg-deb -x "$deb" root
done
if [ "$(dpkg --print-architecture)" = amd64 ]; then
    dpkg --remove-architecture i386
fi

rm -f /efi.img
mkfs.fat -C -n FAMILYOSEFI /efi.img 16384
mmd -i /efi.img ::/EFI ::/EFI/BOOT ::/boot ::/boot/grub
add() { mcopy -i /efi.img "$1" "::$2"; }
add root/usr/lib/shim/shimia32.efi.signed /EFI/BOOT/BOOTIA32.EFI
add root/usr/lib/grub/i386-efi-signed/gcdia32.efi.signed /EFI/BOOT/grubia32.efi
if [ -e root/usr/lib/shim/shimx64.efi.signed ]; then
    add root/usr/lib/shim/shimx64.efi.signed /EFI/BOOT/BOOTX64.EFI
    add root/usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed /EFI/BOOT/grubx64.efi
fi
add /efi-grub.cfg /boot/grub/grub.cfg

cd /
rm -rf "$work" /efi-grub.cfg
