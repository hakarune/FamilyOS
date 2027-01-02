# FamilyOS Launcher

Fullscreen kiosk launcher for the Toddler flavor, per
`Project_Vault/Flavor - Toddler.md`. Built with PyQt5 (not PyQt6) - see
"Tech decisions" below.

## Layout

- `main.py` - entry point.
- `ui/main_window.py` - fullscreen borderless app grid.
- `ui/parent_panel.py` - password-gated parent dashboard modal.
- `ui/first_start.py` - asks for a new password and offers storage setup
  while the public default password is still in use.
- `ui/wifi_dialog.py` - Wi-Fi setup, opened from the parent panel.
- `ui/apps_dialog.py` - chooses which apps the main screen shows, opened
  from the parent panel.
- `ui/update.py` - looks for and installs a new FamilyOS version.
- `ui/back_button.py` - the house button shown over running apps.
- `ui/tool_runner.py` - runs the `familyos-*` scripts for the above.
- `config/apps.json` - the app catalog. Each app is shown as a grid button
  unless a parent hid it (`/var/lib/familyos/hidden-apps.json`).
  Doesn't include a Web Browser entry - see "Tech decisions" below.
- `browser_kiosk.py` - standalone kiosk web browser. Not in
  `apps.json`: `ui/main_window.py`'s `_load_apps` appends a "Web
  Browser" card dynamically, only when
  `/var/lib/familyos/browser-visible` exists (set by the Parent
  Panel's "Choose Apps on Main Screen", default hidden - see
  `../parental-tools/familyos-apps`), then launches it the
  same `subprocess.Popen` way as every other grid app. See "Tech
  decisions" below for why this is a custom `QWebEngineView` rather
  than a full browser app.

## Running (dev)

    pip install -r requirements.txt
    python3 main.py

Not runnable/screenshot-tested in this checkout's environment (no X11
display available here) - verified here only via `python3 -m
py_compile` and manual review. A real QEMU boot test of the CI-built
ISO has since happened (outside this environment) and found several
real bugs - see the parent-panel privilege-bug and display/UX fix
commits, and `docs/future-ideas.md` / `Browser.md` / `Flavor - Toddler.md`
for what that boot test surfaced.

## Tech decisions

- **PyQt5 over PyQt6:** `Development Roadmap.md`'s Phase 1 line says
  "Python/PyQt," not PyQt6 specifically. PyQt5 has a materially better
  packaging track record on Devuan/Debian i386 (see
  `_Base Architecture Overview.md`'s i386/Atom target), which matters
  more here than being on the latest Qt major version. `python3-pyqt5`
  and `python3-pyqt5.qtwebengine` availability on daedalus's `amd64`
  and `i386` indexes is confirmed
  (`devuan-build-docs/confirmed-package-sweep.txt`).
- **Auth is not implemented in this module.** The parent panel pipes
  the typed password via stdin to scripts in `/usr/local/bin/familyos-*`
  (invoked through `sudo`, not the `parental-tools/` source layout -
  see `../parental-tools/README.md`'s "Auth & privilege contract"),
  which perform the real PAM-backed check after sudo has already
  elevated them to root. The panel's own "Unlock" step (action buttons
  start disabled and only enable once `familyos-verify-auth` succeeds)
  is a UI-side convenience gate on top of that, not a second
  independent security boundary.
- **The back button watches the mouse instead of being clicked.** TuxMath
  and TuxTyping take over the mouse and draw over every other window, so
  an ordinary button would vanish and never hear a click.
  `ui/back_button.py` asks X for the pointer's position and button state a
  few times a second, and keeps putting itself back on top. A click asks
  the app to close (Tux Paint then offers to save); holding it for 5
  seconds ends the app. The browser has its own "Done" button and only
  shows the house during full-screen video.
- **`browser_kiosk.py` is a custom embedded `QWebEngineView`, not Min
  or Falkon.** `Browser.md` names Min Browser, but Min is
  Electron-based and has shipped no i386 build since Electron dropped
  32-bit Linux support (~2018) - a hard blocker for the i386/Eee PC
  target. Falkon (QtWebEngine-based, real i386 packaging) was the
  fallback candidate, but it has no native lockdown mode beyond a
  `--fullscreen` toggle - no way to actually disable new tabs or URL
  entry as `Browser.md` describes. A bare `QWebEngineView` has no
  browser-chrome layer at all (no menu, no keybindings, no toolbar
  unless this code adds one), so there's no escape hatch to audit away
  in the first place. See the file's own header comment for the full
  reasoning, and `parental-tools/README.md` for the DoH-bypass
  mitigation this depends on.
- **Web Browser is hidden from the toddler grid by default, and its
  homepage is a parent-curated tile page, not a hardcoded URL.**
  `Flavor - Toddler.md`'s app curation never included a browser; a real
  boot test's "should this need parent unlock" question is resolved by
  keeping it out of `config/apps.json` entirely and instead having
  `ui/main_window.py`'s `_load_apps` append a "Web Browser" card
  dynamically, gated on a marker file
  (`/var/lib/familyos/browser-visible`) the Parent Panel's "Choose
  Apps on Main Screen" sets (unlock-gated like every
  other control there). An earlier round put a direct "Open Browser"
  launch button inside the Parent Panel instead of this toggle -
  corrected, since that made the browser reachable only from inside an
  already-unlocked panel and never actually visible on the toddler's
  own screen at all. The Parent Panel's separate "Allowed Websites"
  section (`familyos-sites`) still lets a parent add/remove sites, each
  one becoming both a tile on the browser's local homepage and an entry
  in `browser_kiosk.py`'s navigation allowlist, unaffected by the
  visibility toggle - see `Browser.md` and
  `devuan-build-docs/confirmed-browser-homepage-domains.txt` for the
  full architecture and domain research.
- **Icon paths resolve against an install root, not CWD.**
  `main_window.py`/`parent_panel.py`/`browser_kiosk.py` all anchor
  icon lookups to `Path(__file__).resolve().parent...` chains that
  land on `launcher/`'s own parent directory - `/opt/familyos/` in the
  installed image, the repo root in a dev checkout - since `graphics/`
  is a sibling of `launcher/` in both. Icons are loaded defensively
  (`.exists()` checked first): a missing icon degrades to a
  label-only/text-fallback button rather than crashing. See
  `graphics/ASSET_INVENTORY.md` for what's actually sourced vs.
  fallback vs. still-missing.
