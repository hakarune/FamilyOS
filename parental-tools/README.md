# parental-tools

Backend scripts invoked by both the FamilyOS Launcher's parent panel
(`../launcher/ui/parent_panel.py`) and the TTY2 `familyos-cli` menu in
this directory. Both front ends are just UI - all privileged logic and
the actual auth decision live here.

## Auth & privilege contract

1. The launcher runs as the `toddler` user (see
   `_Base Architecture Overview.md`'s auto-login flow), so it cannot
   authenticate as `parent` via `su`/PAM from a GUI process with no
   controlling TTY.
2. Instead, `overlays/etc/sudoers.d/familyos-parent` lets `toddler`
   invoke a fixed, whitelisted set of scripts as root via `sudo`, with
   **no** password prompt at the sudo layer - sudo only decides *that*
   toddler may run these specific binaries, not *who* is asking. Both
   callers (`../launcher/ui/parent_panel.py` and `familyos-cli`) must
   actually invoke `sudo /usr/local/bin/familyos-<script>` (the exact
   path this sudoers rule whitelists) to get here - **a real QEMU boot
   test found both callers were invoking the scripts directly instead,
   with no `sudo` at all**, so every privileged action (reboot,
   shutdown, net-toggle, volume) silently ran as the unprivileged
   `toddler` user and failed. Fixed in both.
3. Each privileged script then re-checks identity itself, now running
   as root: it reads a password from stdin (piped by the caller, never
   passed via argv or an env var, so it never shows up in `ps`) and
   verifies it against the `parent` account through the
   `familyos-parent` PAM service
   (`overlays/etc/pam.d/familyos-parent`), via the shared
   `lib/require-parent-auth.sh` helper. **This is the actual gate.**
   `familyos-verify-auth` runs just this check with no side effects,
   for the launcher's "Unlock" step (see `../launcher/ui/parent_panel.py`) -
   this is a UI-side convenience gate so action buttons stay disabled
   until a password actually verifies, not a replacement for this one.
   **This whole gate had nothing to authenticate against on a real
   built image for a long stretch of this project's history**: `parent`
   was created locked (`passwd -l`, no valid password hash at all)
   unless `FAMILYOS_PARENT_PASSWORD` was explicitly set at build time -
   and CI build-log evidence later showed that never actually happened,
   so every real build shipped locked regardless. `parent` now defaults
   to a public, documented starting password (`FamilyOS`) instead - see
   `devuan-build-docs/confirmed-parent-password-preseed.txt` for the
   full mechanism and policy history, `Readme.md`'s "Default Parent
   Password" section for the tradeoff, and `familyos-set-password`
   below for how a parent changes it afterward without rebuilding the
   image.
4. `lib/env-guard.sh` makes real system-changing commands (reboot,
   volume, network rules) print `[DRY RUN] would execute: ...` instead
   of running, unless `/etc/familyos-release` exists - **a real QEMU
   boot test confirmed this marker file was never created by either
   build tool, so every script here always ran in dry-run mode even on
   the real CI-built ISO. Fixed:** both `familyos.blend`'s finalize
   script and the live-build `0020-register-init-scripts.hook.chroot`
   equivalent now write it during the image build.

## Exit code contract

- `0` - succeeded.
- `1` - failed (including failed auth).
- `2` - not implemented yet (the caller should show "coming in a later
  phase," not report success or a generic error). Nothing currently in
  this directory uses this code - every script is now implemented -
  but the contract is kept for any future addition.

## Scripts

| Script | Status | Notes |
| --- | --- | --- |
| `familyos-power` | implemented (dry-run guarded) | reboot/poweroff |
| `familyos-volume` | implemented (dry-run guarded) | `get`, or a cap from 0 to 100. Sets the sound card's own level, which every app's volume works below, and saves it in `/var/lib/familyos/volume-cap`; `familyos-volume-cap` (`overlays/etc/init.d/`) re-applies it at every boot (65 by default). See `lib/volume.sh`. |
| `familyos-media` | implemented (dry-run guarded) | `list`/`add <device> <file>...`/`remove <file>...` - copies videos and music from a USB drive, mounted read-only for just that command, into `/home/toddler/media`. See `lib/media.py`. |
| `familyos-storage` | implemented (dry-run guarded) | `list`/`setup <device>` - creates the `familyos-data` partition that keeps settings and media. Only uses free space on the boot stick or a completely blank drive. See `lib/storage.py`. |
| `familyos-net-toggle` | implemented (dry-run guarded) | `on`/`local`/`off` - `local` reaches home devices (Jellyfin, Plex, printers) but not the internet, `off` reaches nothing. See `lib/net-rules.sh`. Only lasts the current boot - `familyos-net-lock` applies OFF before the network starts at every boot, and the network stays down if that fails (`overlays/etc/network/if-pre-up.d/familyos-net-lock`). |
| `familyos-remount-rw` | implemented (dry-run guarded) | Ownership-gated copy into `/home/toddler/media`, not a literal mount remount - see the script's own header comment for why. Needs the persistence partition described in `iso-builder/live-build/persistence-media/README.md` to survive reboot; degrades safely without it. The directory's `parent:toddler 750` ownership is reasserted every boot by `familyos-media-perms` (`overlays/etc/init.d/`), since live-boot's persistence union mount does not reliably preserve the build-time ownership - see that script's own header comment. |
| `familyos-cli` | implemented | whiptail menu wrapping the scripts above |
| `familyos-verify-auth` | implemented | no-op auth check for the launcher's "Unlock" step - see "Auth & privilege contract" above |
| `familyos-sites` | implemented | `list`/`add <name> <url>`/`remove <host>` for `/var/lib/familyos/allowed-sites.json`, the parent-curated site list (social media in `/etc/familyos/blocked-sites.txt` is refused) `../launcher/browser_kiosk.py`'s homepage and navigation allowlist are both generated from - see `lib/sites-edit.py` (validation, JSON edit) and `lib/render-homepage.py` (regenerates the local homepage after every change). Needs the persistence partition (same as `familyos-remount-rw` below) to survive reboot; degrades safely to the build-time default (four seeded sites - see `docs/default-websites.md`) without it. |
| `familyos-set-password` | implemented (dry-run guarded) | Changes the `parent` account's own password - re-verifies the CURRENT password via `require_parent_auth` before accepting a new one (two-line stdin protocol: current password, then new password), with a minimum-length check. Also saves the new hash (root-only) to `/var/lib/familyos/parent-password.hash`; `familyos-parent-password` (`overlays/etc/init.d/`) restores it at every boot. Needs the persistence partition to survive reboot - without it, the script warns that the default password will return. The actual, permanent way to set/change the parent password - see `devuan-build-docs/confirmed-parent-password-preseed.txt`. |
| `familyos-browser-toggle` | implemented (dry-run guarded) | `on`/`off` - shows or hides the "Web Browser" app card on the toddler main screen (`../launcher/ui/main_window.py`'s `_load_apps`) by creating/removing a marker file, `/var/lib/familyos/browser-visible`. Default OFF (marker absent). Needs the persistence partition (same as `familyos-sites` above) to survive reboot; degrades safely to OFF without it. Does NOT touch the site allowlist that governs what the browser can reach once opened - see `familyos-sites` above for that. |
| `lib/parent-password.sh` | implemented | save/restore of the parent password hash, shared by `familyos-set-password` and the `familyos-parent-password` init script |
| `lib/net-rules.sh` | implemented | shared `apply_net_state on\|off`, used by both `familyos-net-toggle` and the boot-time `familyos-net-lock` init script |
| `lib/sites-edit.py` | implemented | URL validation + JSON add/remove for `familyos-sites`, not meant to be run standalone |
| `lib/render-homepage.py` | implemented | regenerates the browser's local homepage from `allowed-sites.json`, not meant to be run standalone |

## Known open items

- `pamtester` is confirmed available and installed in the real CI-built
  image (`devuan-build-docs/confirmed-package-sweep.txt`,
  `build.log`). Still not independently confirmed: that the
  `familyos-parent` PAM service config is complete and actually accepts
  a correct `parent` password / rejects an incorrect one end-to-end -
  the first real boot test didn't reach this check (blocked by the
  sudo-invocation and path bugs above, now fixed) **and there was no way
  to test it at all until this round**, since `parent` had no password
  to type in the first place. Set `FAMILYOS_PARENT_PASSWORD` for the
  next build (`devuan-build-docs/confirmed-parent-password-preseed.txt`)
  and verify both the correct-password and wrong-password paths on the
  next boot test.
- `iptables-restore`'s full-table-replace behavior (no `--noflush`) in
  `lib/net-rules.sh` is documented/well-understood, but the specific
  rule set has not been applied against real hardware/network
  interfaces - verify on first real build. The same applies to the
  matching IPv6 ruleset loaded with `ip6tables-restore`.
- The DoH mitigation in `browser_kiosk.py`
  (`QTWEBENGINE_CHROMIUM_FLAGS="--disable-features=DnsOverHttpsUpgrade"`)
  targets the correct Chromium base::Feature and is architecturally
  sound (QtWebEngine embeds Chromium's content/net layers, not the
  chrome/browser layer that owns the pref-driven explicit DoH mode a
  full browser exposes - the automatic-upgrade path this flag gates is
  the only way DoH could activate in an app with no settings UI at
  all) - but this reasoning has not been confirmed by running the
  actual built image. Smoke-test before shipping. `lib/net-rules.sh`'s
  DoH-resolver IP blocklist is defense-in-depth underneath this, not a
  substitute, and is not exhaustive.
- `familyos-remount-rw`'s persistence (and, as of this round,
  `familyos-sites`'s allowed-sites list too) depends on a partition that
  doesn't exist until a parent uses **Set Up Storage** (`familyos-storage`), or
  someone masters the boot medium per
  `iso-builder/live-build/persistence-media/README.md` (a post-build
  deployment step, not part of the four development phases - it hasn't
  been re-derived for `live-sdk` specifically, but the mechanism is
  boot-medium-side and tool-agnostic) - without it, both still work but
  only for the current boot session.
- BRAVE+ (`watch.braveplus.com`, one of the four default seeded sites
  in `familyos-sites` - see `docs/default-websites.md`) requires a paid
  account login, and its actual video CDN domain(s) beyond the one
  confirmed (`alpha.uscreencdn.com`) weren't fully enumerable without a
  live, authenticated playback session. KidzTube's YouTube-embedded
  videos may also carry a clickable "Watch on YouTube" escape link out
  of the embedded player - not
  confirmed either way. Both need a real login/playback test - see
  `devuan-build-docs/confirmed-browser-homepage-domains.txt` for the
  full research trail and exactly what to check.
