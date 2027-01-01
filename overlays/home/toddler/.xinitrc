#!/bin/sh
# Launches the FamilyOS kiosk session for the toddler user on X11 start.
#
# Openbox runs as the window manager in the background; the FamilyOS
# Launcher runs in the foreground so the X session's lifetime is tied
# to it - if the launcher exits/crashes, the session ends and TTY1
# returns to a fresh autologin rather than leaving a bare WM running
# with nothing to interact with.
#
# Install path for launcher/ is finalized during Phase 2 packaging;
# /opt/familyos/launcher is the assumed target for this scaffold.

# A toddler kiosk should never blank the screen when idle.
xset s off
xset s noblank
xset -dpms

# Wait until Openbox is ready (it runs the --startup command then). If
# the launcher opens its window first, Openbox takes the window over
# mid-start and Qt never paints it: a black screen on every cold boot.
# Gives up after 10 s rather than never starting the launcher.
ready="$(mktemp -u)"
openbox --startup "touch $ready" &
tries=0
while [ ! -e "$ready" ] && [ "$tries" -lt 100 ]; do
    sleep 0.1
    tries=$((tries + 1))
done
rm -f "$ready"

exec python3 /opt/familyos/launcher/main.py
