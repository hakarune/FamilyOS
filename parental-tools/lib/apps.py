#!/usr/bin/env python3
"""Chooses which apps the main screen shows. Called by familyos-apps.

  list               JSON: [{"name", "icon", "shown"}, ...]
  show <name>...     show exactly these apps and hide the rest

Only what is HIDDEN is saved, so an app added by a later FamilyOS version
shows up by itself. The web browser is the exception: it stays hidden
until a parent asks for it, so its own marker file means "shown".
launcher/ui/main_window.py reads both files.
"""
import json
import os
import sys

APPS_CONFIG = "/opt/familyos/launcher/config/apps.json"
STATE_DIR = "/var/lib/familyos"  # kept across restarts once storage is set up
HIDDEN_FILE = STATE_DIR + "/hidden-apps.json"
BROWSER_FLAG = STATE_DIR + "/browser-visible"
BROWSER = {"label": "Web Browser", "icon": "graphics/icons/kids/browser.svg"}


def fail(message):
    print(message, file=sys.stderr)
    sys.exit(1)


def apps():
    with open(APPS_CONFIG, encoding="utf-8") as f:
        return json.load(f)["apps"]


def hidden():
    try:
        with open(HIDDEN_FILE, encoding="utf-8") as f:
            names = json.load(f)
    except (OSError, ValueError):
        return []
    return names if isinstance(names, list) else []


def list_apps():
    off = hidden()
    found = [(app, app["label"] not in off) for app in apps()]
    found.append((BROWSER, os.path.exists(BROWSER_FLAG)))
    print(json.dumps([
        {"name": app["label"], "icon": app.get("icon", ""), "shown": shown}
        for app, shown in found
    ]))


def show(names):
    known = [app["label"] for app in apps()]
    for name in names:
        if name not in known + [BROWSER["label"]]:
            fail(f"There is no app called {name}.")
    if not names:
        fail("Choose at least one app.")

    # Written beside the target, then renamed, so losing power mid-write
    # cannot leave half a file.
    with open(HIDDEN_FILE + ".new", "w", encoding="utf-8") as f:
        json.dump([name for name in known if name not in names], f)
    os.chmod(HIDDEN_FILE + ".new", 0o644)
    os.replace(HIDDEN_FILE + ".new", HIDDEN_FILE)
    if BROWSER["label"] in names:
        with open(BROWSER_FLAG, "w", encoding="utf-8"):
            pass
    elif os.path.exists(BROWSER_FLAG):
        os.remove(BROWSER_FLAG)
    os.sync()

    print("The main screen has been changed.")
    if not os.path.ismount(STATE_DIR):
        print("It goes back to normal after a restart. Set up storage to keep it.")


if __name__ == "__main__":
    if sys.argv[1] == "list":
        list_apps()
    else:
        show(sys.argv[2:])
