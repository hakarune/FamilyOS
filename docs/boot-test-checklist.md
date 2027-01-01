# FamilyOS boot-test checklist (CI-built `amd64` ISO)

Manual verification checklist for a real boot of the CI-built ISO.
This is the re-test pass after the first QEMU boot test's round of
fixes (commits through `38e74bf`, 2026-08-25) - see `Readme.md`'s
"What's next" and `Project_Vault/Development Roadmap.md` for the
project-level status this hangs off.

The first boot test found real bugs; this round fixed them but none of
the fixes have been verified by an actual boot yet. Items marked
**[first time testable]** could not be exercised on any earlier build.

> The QEMU/emulator test harness itself is not tracked in this repo.
> Steps below assume you can boot the ISO in a local QEMU (or QEMU in
> Docker) VM with a graphical display, e.g. `qemu-system-x86_64 -m 2048
> -smp 2 -cdrom <iso> -boot d` or your existing wrapper around it.

---

## 0. Pre-flight

- [ ] Get a fresh ISO from GitHub Actions: the `familyos-amd64-iso`
      artifact from the latest build of `main` at `38e74bf` or newer
      (artifact retention is 14 days; if it has expired, trigger the
      workflow manually via **Actions -> Build ISO -> Run workflow** on
      `main`).
- [ ] Confirm the artifact's filename includes the right codename -
      `devuan_daedalus_5.0.0_amd64_familyos-live.iso` (not the old
      `beowulf` filename).
- [ ] Note which parent password starting value the build used: the
      CI default is the public **`FamilyOS`** unless the repository
      secret `FAMILYOS_PARENT_PASSWORD` was set. If you set a private
      secret, use that value below instead.
- [ ] Optionally download the `build-log` artifact and confirm the
      account-creation step ran (`passwd: password changed.` lines).
- [ ] Start from a **fresh VM, no persistence partition**. With no
      partition labeled `familyos-data`, changes to
      `/home/toddler/media`, `/var/lib/familyos` (sites list + browser
      toggle) and `/etc/shadow` (password change) do not survive a
      reboot - that is the documented degraded-safe fallback, not a
      failure. Test persistence separately (Section 9).

---

## 1. Boot & display

- [ ] ISO boots through the bootloader into the graphical toddler
      launcher without hanging.
- [ ] Display does **not** start black waiting for mouse movement
      (DPMS/screensaver disabled in `.xinitrc`).
- [ ] Screen stays awake unattended for several minutes.
- [ ] Plymouth: note whether the splash shows and record any console
      errors. **Known open issue, not a regression:** `startpar:
      service(s) returned failure: plymouth` and `unexpectedly
      disconnected from boot status daemon` are the still-open deeper
      plymouthd-on-sysvinit problem (`Readme.md` -> "What's next").
      Capture the full boot log if you can (see Section 8 for TTY2).
- [ ] `toddler` auto-logs in on TTY1 with no password prompt; X +
      Openbox + launcher come up.

---

## 2. Main screen (launcher grid)

- [ ] Grid shows the five configured app cards: **GCompris, Tux Paint,
      TuxMath, TuxTyping, Media Player**.
- [ ] **No "Web Browser" card** on a fresh boot (hidden by default).
- [ ] Cards have visible icons (~72px), distinct colors, consistent
      button sizing, and readable labels.
- [ ] Layout fits the screen with the low-profile parent anchor icon
      visible and clickable. If you can boot at the smaller target
      resolutions, test **1024x600** and **800x480** specifically -
      the grid is responsive and the anchor must stay on-screen.
- [ ] Clicking the parent anchor opens the "Parent Settings" dialog.

---

## 3. App launches

- [ ] **GCompris** opens fullscreen.
- [ ] **Tux Paint** opens fullscreen (previously opened windowed;
      now passes `--fullscreen=native`).
- [ ] **TuxMath** opens fullscreen; its icon/label render correctly.
- [ ] **TuxTyping** opens fullscreen; its icon/label render correctly.
- [ ] **Media Player** with an empty `/home/toddler/media` shows the
      "No media yet" message box (not silent nothing).
- [ ] Escape in GCompris / Tux Paint shows the app's own quit
      confirmation and returns to the launcher. (**Known open UX
      issue, not a regression:** Escape is the only, undiscoverable
      way back from third-party apps - logged in
      `docs/future-ideas.md`.)

---

## 4. Parent Panel & authentication

**[first time testable]** - the sudo/path bugs and the
`read`/EOF/`set -e` auth bug are all fixed, and a real parent password
hash now exists on every build.

- [ ] Before unlocking, all action buttons ("Internet: ON/OFF",
      "Reboot", "Shutdown", "Remount RW", "Set Volume Cap", "Show
      Browser on Main Screen: ON/OFF", sites list/Add/Remove, "Change
      Password") are **disabled**.
- [ ] **Wrong password** (e.g. `wrongpass`) -> "Failed" /
      "Authentication failed.", buttons stay disabled.
- [ ] **Correct password** (`FamilyOS` or your build secret) ->
      unlocked; buttons and the sites list become enabled; no "Failed"
      dialog.
- [ ] "Allowed Websites" list shows the four seeded defaults:
      **KidzSearch**, **BRAVE+**, **Starfall**, **Ducksters** (this
      list was previously squeezed to zero height - confirm it's
      visible at 800x480 and that the dialog scrolls).
- [ ] **Close** button is visible at the bottom without scrolling, on
      both large and 800x480 displays, and returns to the toddler
      launcher.
- [ ] Confirm actions are no longer dry-run: `/etc/familyos-release`
      exists on the image and action outputs do **not** say
      `[DRY RUN]`.
- [ ] **Internet: ON** -> reports success; with network available,
      connectivity works (e.g. browser loads a site, or `ping` from
      TTY2). **Internet: OFF** -> reports success; WAN is blocked
      while LAN still works.
- [ ] Reboot the VM and confirm internet is **OFF again by default**
      (fail-safe boot baseline via `familyos-net-lock`).
- [ ] **Set Volume Cap** -> reports success without `[DRY RUN]`.
- [ ] **Remount RW** with a real file path (e.g. a media file placed
      somewhere readable in the guest) -> reports success and the file
      appears in `/home/toddler/media`; Media Player then plays it.
- [ ] **Reboot** and **Shutdown** buttons actually reboot/power off
      the VM (save these for the end if you still have checks left).

---

## 5. Change Parent Password

- [ ] Wrong **current** password -> fails ("Authentication failed."),
      password unchanged.
- [ ] New password shorter than 8 characters -> rejected
      client-side ("Too short").
- [ ] New and confirm don't match -> rejected client-side.
- [ ] Valid current password + matching new password (8+ chars) ->
      "Parent password changed."
- [ ] Close and reopen the Parent Panel: old password is rejected, new
      password unlocks.
- [ ] Cross-check on TTY2: log in as `parent` with the new password
      (and confirm the old one fails).
- [ ] **Known current behavior to record:** with no persistence
      partition, this password change lives in the tmpfs upper layer
      and will revert to the build default after reboot
      (`persistence.conf` only unions `/home/toddler/media` and
      `/var/lib/familyos`). Confirm this happens; if persisting the
      password across reboots matters, log it as an open item.

---

## 6. Browser

- [ ] Unlock the Parent Panel, click **"Show Browser on Main Screen:
      ON"**, close the panel -> a **"Web Browser"** card appears on the
      main screen immediately in the same session (no reboot needed).
- [ ] Open Web Browser: fullscreen kiosk, local tile homepage with the
      four default site tiles, visible **Done** button, no URL bar,
      no tabs.
- [ ] With Internet ON, click each tile:
  - [ ] **KidzSearch** loads (try a search and a KidzTube video).
  - [ ] **Starfall** loads a free activity.
  - [ ] **Ducksters** loads a game/reference page (ads may appear -
        disclosed exception, not a bug).
  - [ ] **BRAVE+** login page loads (see playback test below).
- [ ] **KidzTube / YouTube embed:** play a video; confirm it renders.
      Then check whether any "Watch on YouTube" branding is clickable
      and what happens - a top-level `youtube.com` navigation must be
      **blocked** (embed hosts are iframe-only), not open full YouTube.
- [ ] **BRAVE+ login/playback** (only if you have a test account):
      log in and confirm video plays. If login redirects to another
      domain or video won't play, note whether the player is
      iframe-based - see
      `devuan-build-docs/confirmed-browser-homepage-domains.txt`.
- [ ] Try navigating to a non-allowlisted host (a link off an allowed
      page to some external site) -> blocked.
- [ ] In the Parent Panel **"Allowed Websites"**, add a site (name +
      https URL) -> appears in the list. Open/reopen the browser ->
      new tile on the homepage and reachable. Remove it -> disappears.
- [ ] Toggle **"Show Browser on Main Screen: OFF"**, close panel ->
      Web Browser card disappears from the main screen.
- [ ] **DoH smoke test (not yet verified on a real image):** confirm
      the browser has `QTWEBENGINE_CHROMIUM_FLAGS` with
      `--disable-features=DnsOverHttpsUpgrade`, and that the DoH
      resolver IPs (1.1.1.1, 8.8.8.8, 9.9.9.9, etc.) are dropped by
      `iptables` rules even when Internet is ON.

---

## 7. Network & DNS lockdown

- [ ] On fresh boot (Internet OFF), `/etc/resolv.conf` contains the
      locked FamilyOS nameservers (`193.110.81.1`, `185.253.5.1`,
      `208.67.222.123`, `208.67.220.123`) and is immutable
      (`lsattr /etc/resolv.conf` shows the `i` attribute).
- [ ] DHCP lease renewal does not overwrite `/etc/resolv.conf`.
- [ ] With Internet OFF: outbound WAN connections are dropped, but
      loopback/LAN addresses (10/8, 172.16/12, 192.168/16) still work.
      Same for IPv6, if the VM has it: `ping -6 2606:4700::6810:84e5`
      fails with Internet OFF and works with Internet ON.
- [ ] With Internet ON: normal web access works; DoH resolver IPs
      remain blocked.
- [ ] `/home/toddler/media` exists as `parent:toddler` mode `750`
      after boot (`familyos-media-perms`).

---

## 8. TTY2 recovery, parent console & logs

- [ ] `Ctrl+Alt+F2` shows a standard login prompt; `parent` can log in
      with the current password.
- [ ] Logging in as `parent` on TTY2 auto-runs `familyos-cli`
      (whiptail menu) via `~/.bash_profile`.
- [ ] Run at least one `familyos-cli` action with the correct password
      -> succeeds, no `[DRY RUN]` (`sudoers.d/familyos-parent` covers
      both `toddler` and `parent`).
- [ ] Cancel a `familyos-cli` password prompt -> returns to the menu,
      does not log out.
- [ ] **Root lockdown:** logging in as `root` with password `toor` on
      TTY2 is rejected, and `/etc/sudoers.d/live` does not exist (if
      it does, `live-config.noroot` did not take effect and `toddler`
      has full root).
- [ ] No SSH server: nothing listens on port 22 (`ss -tln`).
- [ ] Launcher/X session errors are captured in
      `/home/toddler/.familyos-xsession.log` on TTY2 if anything
      crashed or failed to launch.
- [ ] `Ctrl+Alt+F1` (or Alt+F1) returns to the graphical launcher.

---

## 9. Persistence partition (when you have a medium to test with)

Not yet build-tested or re-derived for `live-sdk` - the mechanism is
boot-medium-side and tool-agnostic (`iso-builder/live-build/persistence-media/README.md`).

- [ ] Boot with a partition (or loopback file) labeled exactly
      `familyos-data`, ext4/FAT, containing `persistence.conf`.
- [ ] Add a media file, add/remove a site, and turn the browser
      toggle ON; reboot.
- [ ] Confirm all three survive: file still in `/home/toddler/media`,
      site list unchanged, Web Browser card still visible.
- [ ] Remove the partition and boot again -> image resets to the four
      defaults, empty media folder, browser hidden.

---

## 10. Record results

When reporting back, for each failure note:

- exact on-screen message or console output,
- what you did immediately before it,
- whether it also happened in the previous boot test (regression vs.
  still-open),
- the relevant TTY2 log (`/home/toddler/.familyos-xsession.log`) and
  `build.log` if it looks build-related.

Anything that can't be confirmed from a real boot should stay listed
as unverified in `parental-tools/README.md`'s "Known open items" and
`Readme.md`'s "What's next" rather than being marked done.
