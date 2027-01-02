# FamilyOS

An intentionally lightweight, systemd-free, custom Linux distribution built on top of **Devuan GNU/Linux**, engineered to be compatable with older hardware and family-focused environments.

FamilyOS is designed to revive aging machines, strip out corporate telemetry and unnecessary background plumbing, and provide a secure, predictable, and low-maintenance digital sandbox for children and families.

---

> ## ⚠️ Default Parent Password
>
> Every built image ships with the `parent` account password set to a
> known, public default: **`FamilyOS`**. This is the same convention as
> a router or IoT device shipping a default credential printed in its
> manual - a working starting point, not a real security boundary.
>
> **The first start asks for a new one**, then offers to set up storage
> so it is kept. "Not Now" skips it, and the next start asks again. You
> can also change it later in the Parent Panel, under "Change Parent
> Password". Neither needs a rebuild - see
> `parental-tools/familyos-set-password`.
>
> **The change only survives a restart if the boot medium has a
> `familyos-data` partition** (see
> `iso-builder/live-build/persistence-media/README.md`). Without one,
> the default password comes back at every boot, and the Parent Panel
> says so when you change it.
>
> Anyone who has read this README knows the default. Leaving it in
> place on a machine a child actually uses gives that child (or anyone
> else) unsupervised parent-level control - site allowlist, app
> access, network lockdown, all of it.

---

## Project Core Pillars

1. **Systemd-Free Architecture**  
   Built natively on **Devuan**. Utilizing `sysvinit` (via `live-config-sysvinit`) to eliminate modern service bloat, reduce attack vectors, and ensure blindingly fast boots on legacy spinning disks.
   
2. **Aggressive Resource Optimization**  
   Targeting older desktop and laptop hardware. Memory consumption at idle is restricted to absolute minimum thresholds by using **Openbox** - an ultra-light window manager - instead of a heavy desktop environment.

3. **Digital Privacy & Sovereignty**  
   Zero diagnostic telemetry, zero forced background connections, and out-of-the-box local network protection (`familyos-net-lock`, `familyos-dns-lock`).

4. **Resilient Family Sandbox**  
   A read-only squashfs root with a `live-boot` OverlayFS/tmpfs upper layer, easily manageable user space permissions, and an automated Openbox kiosk session to ensure the OS cannot be accidentally bricked by unprivileged users.

5. **Neutral, Conservative Default Web Content**  
   The kiosk browser ships with a short, deliberately conservative default site allowlist - ad-free (or explicitly disclosed where not), appropriate for children as young as 5, and free of contested social, political, or religious framing, so a family of any background can boot the image and find the out-of-the-box web content unobjectionable on those grounds. This is a floor, not a ceiling: every default is fully parent-removable, and parents are expected to add their own approved sites via the Parent Panel. See `docs/default-websites.md` for the selection criteria and reasoning.

---

## Technical Architecture

| Component | Choice | Rationale |
| :--- | :--- | :--- |
| **Upstream Base** | Devuan `daedalus` (Devuan 5, bookworm-based) | Solid Debian core reliability without the systemd pid1/journald footprint. |
| **Init System** | `sysvinit` + `live-config-sysvinit` | Predictable, lightweight, shell-script driven initialization process. |
| **Window Manager** | Openbox | Maximizes video memory and CPU cycles for user-space applications. |
| **Package Manager**| `apt` + `dpkg` | Native Debian package ecosystem. |
| **File System**   | squashfs (read-only root) + OverlayFS/tmpfs, `ext4`/FAT for the optional persistence partition | Live-boot's standard immutable-root mechanism; no Btrfs anywhere in this project (persistence is a plain partition, not a snapshotting filesystem). |
| **ISO Build Tooling** | `live-sdk` + `libdevuansdk` (Devuan's own build tooling) | Replaced `live-build` after it kept surfacing Ubuntu-vs-Devuan host-OS default mismatches in CI - see `Project_Vault/Development Roadmap.md`'s rebase note. |

---

## Repository Structure

```text
FamilyOS/
├── iso-builder/            # ISO build tooling: live-sdk/ (current, CI-driven),
│                           # live-build/ (superseded, kept as fallback)
├── overlays/               # Files injected directly into the live ISO root
│   ├── etc/                # Immutable DNS, openbox rc.xml, sudoers.d, init.d
│   └── home/                # toddler/ (kiosk session) and parent/ (admin) homes
├── launcher/               # FamilyOS Launcher - fullscreen kiosk menu (Python/PyQt5)
├── parental-tools/         # Privileged backend scripts + familyos-cli (TTY2)
├── graphics/               # SVGs, Plymouth theme, branding
├── docs/                   # Build/usage documentation, asset sourcing decisions
├── devuan-build-docs/      # Research trail: package/tooling facts verified against
│                           # Devuan's real archives, backing the fixes above
├── Project_Vault/          # Design docs: roadmap, architecture, per-flavor specs
└── Readme.md               # This file
```

## Project Status

**All four planned phases are complete**, and CI has produced a real,
successful `amd64` FamilyOS ISO - built with `iso-builder/live-sdk/`
(Devuan's own build tooling), not the originally-planned `live-build`
(now superseded, kept as a fallback - see
`iso-builder/live-build/README.md`).

- [x] **Phase 1 - Repository & Tool Scaffolding**: launcher, parental-tools,
      and overlay structure in place.
- [x] **Phase 2 - Live Build Infrastructure**: auto-login, Openbox lockdown,
      package profiles - originally on `live-build`, rebuilt on `live-sdk`.
- [x] **Phase 3 - System Hardening**: OverlayFS immutable root, DNS/network
      lockdown, kiosk browser - originally on `live-build`, rebuilt on
      `live-sdk`.
- [x] **Phase 4 - Branding & ISO Mastering**: Plymouth theme, icon/asset
      set, and a real CI-built `.iso` artifact.

Full phase-by-phase detail and the live-build → live-sdk rebase rationale:
`Project_Vault/Development Roadmap.md`.

### Architecture support

CI builds two ISOs: **`amd64`** for ordinary 64-bit computers, and
**`i386`** for 32-bit ones such as old netbooks. The `i386` kernel needs
a processor with PAE, which nearly all 32-bit machines since the late
1990s have (some early Pentium M laptops don't). Neither has been tested
on real hardware yet, only in virtual machines.

### Wi-Fi

Wi-Fi is never set up or started on its own. When a parent turns on the
internet (or Home Network Only) in the Parent Panel and the computer has
no wired connection, it offers a list of networks; the choice is kept if
storage is set up. Turning the internet off disconnects Wi-Fi too. WPA2,
WPA3 and open networks work; WEP and company sign-in networks don't.

Most Wi-Fi adapters need firmware that is not free software, so the image
includes Devuan's `firmware-*` packages for Intel, Atheros, Realtek,
Broadcom and other common adapters. Broadcom's oldest chips (`b43`) are
not covered: their firmware can't be redistributed.

### Updates

**Update FamilyOS** in the Parent Panel downloads the newest
[release](https://github.com/hakarune/FamilyOS/releases) and replaces the
whole system, apps included, when the computer restarts. The parent
password, settings, videos and music are kept if storage is set up.

It needs a USB stick of 8 GB or more, because the new version is written
next to the running one and checked before it is used. Losing power half
way leaves the old version working. If a new version doesn't work, tap
**Esc** during the first few seconds of starting up and choose **Previous
version**. See `parental-tools/lib/update.py`.

A stick where storage was set up before this feature existed has no room
for the second copy: write the newest image to it once.

### Which computers can start it

Both newer computers (UEFI, with Secure Boot on or off) and older ones
(BIOS). The 64-bit image also starts 64-bit computers that have 32-bit
UEFI, such as some small laptops from around 2014. Apple computers and
computers with ARM processors are not supported.

To start from the stick, open the computer's boot menu as it starts -
often F12, F9, F2 or Esc - and choose the USB stick.

---

## Building & Contributing

Real build validation happens via GitHub Actions
(`.github/workflows/build-iso.yml`), which builds both ISOs on a
real Ubuntu runner (this repo's own authoring environment cannot run
either build tool locally - see `iso-builder/live-sdk/README.md`).

### Prerequisites

To build the distribution image from source, you will need a clean
Debian/Devuan build environment with the following dependencies staged:

* Devuan's `debootstrap` (with the `daedalus` suite script - Ubuntu's
  stock `debootstrap` package doesn't ship it)
* `live-sdk` / `libdevuansdk` (`zsh`) - see `iso-builder/live-sdk/README.md`
* `xorriso`
* `squashfs-tools`

The `parent` account is preseeded with a real starting password on
every build - see "Default Parent Password" above. By default that
value is the public `FamilyOS` default; to build with a different
starting password instead, set `FAMILYOS_PARENT_PASSWORD` (locally as
an exported env var, or as a GitHub Actions repository secret for CI)
before building - see
`devuan-build-docs/confirmed-parent-password-preseed.txt` for the full
mechanism. A private override value, if you set one, is a good fit for
`PARENT_PASSWORD.local.txt` at the repo root (gitignored, never
committed).

### Publishing a release

1. Describe the changes in `docs/release-notes.md` and push to `main`.
2. Push a tag with a higher version number, such as `v1.0.1`.

CI builds both versions and publishes them only if both pass. Every
installed FamilyOS offers the newest release as an update, so test the
same commit's image first.

## What's next

With all four planned phases done and a real ISO building in CI, the
remaining work is validation and polish rather than new infrastructure:

- **Real hardware.** Everything so far has been tested in virtual
  machines, Wi-Fi with simulated adapters. Checklist:
  `docs/boot-test-checklist.md`.
- **Splash handover.** The splash shows the logo, but in some starts
  (about 1 in 5 in virtual machines) Plymouth crashes in its own code
  just as the main screen takes over. Two lines of text ("unexpectedly
  disconnected from boot status daemon", "failure: plymouth") show for a
  moment; nothing else is affected.
- **BRAVE+ and KidzTube** still need a test with a real login and real
  videos - see `devuan-build-docs/confirmed-browser-homepage-domains.txt`.
- **Ongoing content/asset polish** - `graphics/ASSET_INVENTORY.md` and
  `docs/Asset_Sourcing.md` track which icons are still Papirus fallbacks
  rather than sourced from the intended sugar-artwork set. Also: the
  Media Player app has nothing to play until a parent actually adds a
  file from a USB drive (Parent Settings -> Add or Remove Videos and
  Music) - not a bug,
  but worth a bundled sample/placeholder if a working demo out of the
  box matters.
- **Future ideas logged, not built:** see `docs/future-ideas.md`
  (multiple interface flavors).

---

## 📄 License

This project is open-source software licensed under the GPL-v3. See the `LICENSE` file for full terms and conditions.
