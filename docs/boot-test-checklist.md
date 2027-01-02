# FamilyOS boot-test checklist

Manual verification checklist for a real boot of the CI-built ISO.
Items marked **[first time testable]** could not be exercised on the
earliest builds.

> The QEMU/emulator test harness itself is not tracked in this repo.
> Steps below assume you can boot the ISO in a local QEMU (or QEMU in
> Docker) VM with a graphical display, e.g. `qemu-system-x86_64 -m 2048
> -smp 2 -cdrom <iso> -boot d` or your existing wrapper around it.

---

## 0. Pre-flight

- [ ] Get a fresh ISO from GitHub Actions: the `familyos-amd64-iso`
      artifact (`familyos-i386-iso` for a 32-bit computer) from the
      latest build of `main`
      (artifact retention is 14 days; if it has expired, trigger the
      workflow manually via **Actions -> Build ISO -> Run workflow** on
      `main`).
- [ ] Note which parent password starting value the build used: the
      CI default is the public **`FamilyOS`** unless the repository
      secret `FAMILYOS_PARENT_PASSWORD` was set. If you set a private
      secret, use that value below instead.
- [ ] Optionally download the `build-log-amd64` artifact and confirm the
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
      (`.xinitrc` waits for Openbox before opening the launcher). Check
      on a **cold** boot; restarting X never showed the problem.
- [ ] Screen stays awake unattended for several minutes.
- [ ] The green splash with the FamilyOS logo shows while starting. Two
      lines of Plymouth errors just before the launcher are a known
      cosmetic issue (`Readme.md` -> "What's next").
- [ ] `toddler` auto-logs in on TTY1 with no password prompt; X +
      Openbox + launcher come up.
- [ ] **First start:** a "Welcome, parents!" screen asks for a new
      password. Fewer than 8 characters, two different entries and
      `FamilyOS` are refused. `Escape` does not close it.
- [ ] After saving, it offers **Set Up Storage**, then a restart. After
      that restart the new password works and the screen does not return.
- [ ] On another fresh start, **Not Now** opens the launcher, and the
      next start asks again.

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
- [ ] Each app shows a small green house button at the bottom right.
      Clicking it closes the app and returns to the launcher; Tux Paint
      asks first, so a drawing can be saved.
- [ ] Holding the button for 5 seconds closes an app that has frozen.

---

## 4. Parent Panel & authentication

**[first time testable]** - the sudo/path bugs and the
`read`/EOF/`set -e` auth bug are all fixed, and a real parent password
hash now exists on every build.

- [ ] Before unlocking, all action buttons ("Internet: ON/OFF", "Home Network Only", "Wi-Fi Network",
      "Reboot", "Shutdown", "Add or Remove Videos and Music", "Set Up
      Storage", "Set Volume Cap", "Update FamilyOS", "Choose Apps on Main Screen", sites list/Add/Remove, "Change
      Password") are **disabled**.
- [ ] **Wrong password** (e.g. `wrongpass`) -> "Failed" /
      "Authentication failed.", buttons stay disabled.
- [ ] **Choose Apps on Main Screen:** untick two apps, Save, close the
      panel -> they are gone and the others fill the screen with the
      same colours as before. Unticking every app is refused. With
      storage set up, the choice survives a restart.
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
      TTY2). **Internet: OFF** -> reports success; nothing is
      reachable, home network included. **Home Network Only** -> a home
      device (Jellyfin, Plex, a printer) is reachable, the internet is
      not.
- [ ] Reboot the VM and confirm internet is **OFF again by default**
      (fail-safe boot baseline via `familyos-net-lock`).
- [ ] **Set Volume Cap** -> reports success without `[DRY RUN]`, and the
      box shows the saved cap next time the panel is unlocked.
- [ ] **Add or Remove Videos and Music** with a USB drive plugged in ->
      lists its videos and music; selected files are copied and Media
      Player plays them. Removing one takes it out of the list.
- [ ] In Media Player, hold `0` (volume up): it stops at 100%. Music
      shows a player window, and `q` closes it.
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
- [ ] With **no** persistence partition, the success message also warns
      that the password goes back to the default after a restart -
      and after a reboot, it does.
- [ ] With a persistence partition (Section 9), there is no warning, and
      after a reboot the new password works and `FamilyOS` is rejected.

---

## 6. Browser

- [ ] Unlock the Parent Panel, click **"Choose Apps on Main Screen"**,
      tick **Web Browser**, Save, close the panel -> a **"Web Browser"** card appears on the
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
- [ ] Untick **Web Browser** in "Choose Apps on Main Screen", Save,
      close panel -> Web Browser card disappears from the main screen.
- [ ] A page's full-screen video fills the screen; `Escape` brings back
      the Home and Done buttons.
- [ ] With storage set up, a site sign-in (e.g. Jellyfin) survives a
      restart.
- [ ] **DoH smoke test (not yet verified on a real image):** confirm
      the browser has `QTWEBENGINE_CHROMIUM_FLAGS` with
      `--disable-features=DnsOverHttpsUpgrade`, and that the DoH
      resolver IPs (1.1.1.1, 8.8.8.8, 9.9.9.9, etc.) are dropped by
      `iptables` rules even when Internet is ON.

---

## 7. Network & DNS lockdown

- [ ] On fresh boot (Internet OFF), `/etc/resolv.conf` contains the
      locked FamilyOS nameservers (`185.228.168.168`, `185.228.169.168`) and is immutable
      (`lsattr /etc/resolv.conf` shows the `i` attribute).
- [ ] DHCP lease renewal does not overwrite `/etc/resolv.conf`.
- [ ] With Internet OFF: every outbound connection is dropped, home
      network included; only getting an address (DHCP) is allowed.
      With Home Network Only, private addresses (10/8, 172.16/12,
      192.168/16) work and DNS servers, the router's included, do not.
      Same for IPv6, if the VM has it: `ping -6 2606:4700::6810:84e5`
      fails with Internet OFF and works with Internet ON.
- [ ] With Internet ON: normal web access works; DoH resolver IPs and
      every DNS server except the two locked ones remain blocked.
- [ ] Startup prompt: hold Shift, or press Caps Lock, as the computer
      starts -> no `boot:` prompt appears.
- [ ] Adding `facebook.com` to Allowed Websites is refused, and a
      Facebook or X embed on an allowed page stays empty.
- [ ] `/home/toddler/media` exists as `parent:toddler` mode `750`
      after boot (`familyos-media-perms`).

### Wi-Fi (on a computer with a Wi-Fi adapter and no network cable)

- [ ] After starting, Wi-Fi is off and nothing mentions it.
- [ ] **Wi-Fi Network** with the internet off -> says to turn on Internet
      or Home Network Only first.
- [ ] **Internet: ON** -> opens the Wi-Fi window with the networks
      nearby. A wrong password gives a clear message; the right one
      connects, and a website opens.
- [ ] **Internet: OFF** disconnects Wi-Fi. Turning it on again
      reconnects without asking.
- [ ] With storage set up, the network is remembered after a restart, but
      Wi-Fi stays off until a parent turns on the internet.
- [ ] A hidden network works, and **Forget Saved Network** forgets it.

---

### Newer and older computers

- [ ] The stick starts a newer computer (UEFI) with **Secure Boot on**, and
      an older one (BIOS).
- [ ] After an update, the same stick still starts both, and both run the
      new version.

### Updates (USB stick of 8 GB or more, internet on)

- [ ] **Update FamilyOS** with the newest version installed -> says it is
      up to date.
- [ ] With an older release: it downloads, shows progress, and asks to
      restart. Afterwards the new version runs, and the password,
      settings and media are still there.
- [ ] Cancel half way, and separately switch the computer off half way:
      the old version still starts both times.
- [ ] Tap Esc as the computer starts after an update -> **Previous
      version** starts the old one.

---

## 8. TTY2 recovery, parent console & logs

- [ ] `Ctrl+Alt+F2` shows a standard login prompt; `parent` can log in
      with the current password. `Ctrl+Alt+F3` to `F6` also ask for a
      login - if any shows a `toddler` shell, `live-config.noautologin`
      did not take effect.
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

## 9. Storage (persistence partition)

See `iso-builder/live-build/persistence-media/README.md`. Needs a USB
stick larger than the ISO, or a second, completely blank drive.

- [ ] **Set Up Storage** in the Parent Panel offers the free space on the
      boot stick, and never a drive that has anything on it. Accept,
      then restart.
- [ ] Add a media file, add/remove a site, turn the browser toggle ON,
      set the volume cap, and change the parent password; reboot.
- [ ] Confirm all five survive: file still in `/home/toddler/media`,
      site list unchanged, Web Browser card still visible, volume cap
      unchanged, new password works and `FamilyOS` does not.
- [ ] As `toddler`, `/var/lib/familyos/parent-password.hash` is not
      readable.
- [ ] Remove the partition and boot again -> image resets to the four
      defaults, empty media folder, browser hidden, default password.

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
