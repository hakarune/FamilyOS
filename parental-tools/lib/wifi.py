#!/usr/bin/env python3
"""Wi-Fi: joins one saved network, only while a parent has internet on.

Nothing here runs at startup. familyos-net-toggle calls `up` after a
parent chooses Internet ON or Home Network Only, and `down` for OFF, so
the Wi-Fi adapter stays off until then. Scanning and joining are refused
while the network is off.

Network names are passed around as hex: a name is up to 32 arbitrary
bytes, not necessarily text.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

STATE_FILE = Path("/run/familyos-net-state")  # lib/net-rules.sh
SAVED = Path("/var/lib/familyos/wifi.conf")
TRIAL = Path("/run/familyos-wifi-trial.conf")
ACTIVE = Path("/run/familyos-wifi-active.conf")
LOG = Path("/run/familyos-wifi.log")
CONTROL_DIR = "/run/familyos-wpa"
WPA_PID = Path("/run/familyos-wpa.pid")
NET = Path("/sys/class/net")
JOIN_SECONDS = 20
ADDRESS_SECONDS = 25


class WifiError(Exception):
    pass


def call(*cmd, timeout=15):
    """Runs a command; returns (exit code, stdout, stderr)."""
    try:
        done = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return 124, "", "timed out"
    return done.returncode, done.stdout.decode(errors="replace"), done.stderr.decode(errors="replace")


def adapter():
    names = sorted(p.name for p in NET.iterdir() if (p / "phy80211").exists())
    return names[0] if names else None


def network_on():
    try:
        return STATE_FILE.read_text().strip() in ("on", "local")
    except OSError:
        return False


def require_ready():
    """The adapter's name, switched on and ready to use."""
    if not network_on():
        raise WifiError("Turn on Internet or Home Network Only first.")
    name = adapter()
    if name is None:
        raise WifiError("No Wi-Fi adapter was found.")
    for switch in Path("/sys/class/rfkill").glob("rfkill*"):
        try:
            if (switch / "type").read_text().strip() != "wlan":
                continue
            hard = (switch / "hard").read_text().strip() == "1"
            if (switch / "soft").read_text().strip() == "1":
                (switch / "soft").write_text("0")
        except OSError:
            continue  # unplugged meanwhile
        if hard:
            raise WifiError("Wi-Fi is turned off by a switch or key on the computer. Turn it on, then try again.")
    code, _, err = call("ip", "link", "set", name, "up")
    if code:
        raise WifiError(f"The Wi-Fi adapter could not be turned on: {err.strip()}")
    return name


def unescape(text):
    r"""iw prints unusual bytes in names as \xNN."""
    return re.sub(rb"\\x([0-9a-f]{2})", lambda m: bytes([int(m[1], 16)]), text.encode("latin-1", "replace"))


def parse_scan(text):
    """Strongest entry per network name, strongest first."""
    found = {}
    for block in re.split(r"^BSS ", text, flags=re.M)[1:]:
        ssid = re.search(r"^\tSSID: (.*)$", block, re.M)
        signal_level = re.search(r"^\tsignal: (-?[\d.]+)", block, re.M)
        raw = unescape(ssid[1]) if ssid else b""
        if not raw.strip(b"\0"):
            continue  # hidden
        suites = " ".join(re.findall(r"Authentication suites: (.*)", block))
        if "PSK" in suites or "SAE" in suites:
            security = "password"
        elif "RSN:" in block or "WPA:" in block or "Privacy" in block:
            security = "unsupported"  # company sign-in, or obsolete WEP
        else:
            security = "open"
        entry = {
            "id": raw.hex(),
            "name": raw.decode("utf-8", "replace"),
            "signal": float(signal_level[1]) if signal_level else -100.0,
            "security": security,
        }
        if entry["signal"] > found.get(entry["id"], {"signal": -999})["signal"]:
            found[entry["id"]] = entry
    return sorted(found.values(), key=lambda e: -e["signal"])


def scan():
    name = require_ready()
    err = ""
    for _ in range(6):  # the adapter is often briefly busy just after starting
        # Slow while connected: the adapter keeps returning to its network.
        done = subprocess.run(["iw", "dev", name, "scan"], capture_output=True, check=False, timeout=60)
        if done.returncode == 0:
            # latin-1 keeps every byte, for unescape().
            return parse_scan(done.stdout.decode("latin-1"))
        err = done.stderr.decode(errors="replace").strip()
        time.sleep(1)
    raise WifiError(f"Could not look for Wi-Fi networks: {err}")


def config_text(ssid_hex, key, hidden=False):
    if not re.fullmatch(r"(?:[0-9a-f]{2}){1,32}", ssid_hex):
        raise WifiError("That network name is not valid.")
    lines = [f"ctrl_interface={CONTROL_DIR}", "sae_pwe=2", "network={", f"\tssid={ssid_hex}"]
    if hidden:
        lines.append("\tscan_ssid=1")
    if key:
        # Printable ASCII only, so a key can't add lines to this file.
        if not re.fullmatch(r"[ -~]{8,63}", key):
            raise WifiError("A Wi-Fi password is 8 to 63 letters, numbers and symbols.")
        lines += ["\tkey_mgmt=WPA-PSK WPA-PSK-SHA256 SAE", "\tieee80211w=1", f'\tpsk="{key}"']
    else:
        lines.append("\tkey_mgmt=NONE")
    return "\n".join(lines + ["}", ""])


def write_private(path, text):
    new = path.with_name(path.name + ".new")
    fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(new, path)


def name_in(path):
    """The network name in one of our own config files, or None."""
    try:
        match = re.search(r"^\tssid=([0-9a-f]+)$", path.read_text(), re.M)
    except OSError:
        return None
    return bytes.fromhex(match[1]).decode("utf-8", "replace") if match else None


def has_address(name):
    return "inet " in call("ip", "-4", "-o", "addr", "show", "dev", name, "scope", "global")[1]


def joined(name):
    return "wpa_state=COMPLETED" in call("wpa_cli", "-p", CONTROL_DIR, "-i", name, "status")[1]


def wired():
    for path in NET.iterdir():
        if path.name != "lo" and not (path / "phy80211").exists() and has_address(path.name):
            return True
    return False


def stop_process(pid_file):
    try:
        pid = int(pid_file.read_text())
        command = Path(f"/proc/{pid}/comm").read_text().strip()
        if command in ("wpa_supplicant", "dhclient"):
            os.kill(pid, signal.SIGTERM)
            for _ in range(20):
                if not Path(f"/proc/{pid}").exists():
                    break
                time.sleep(0.1)
    except (OSError, ValueError):
        pass
    pid_file.unlink(missing_ok=True)


def dhcp_pid(name):
    return Path(f"/run/dhclient.{name}.pid")


def down():
    name = adapter()
    if name:
        stop_process(dhcp_pid(name))
    stop_process(WPA_PID)
    ACTIVE.unlink(missing_ok=True)
    if name:
        call("ip", "addr", "flush", "dev", name)
        call("ip", "link", "set", name, "down")


def join(config):
    """Joins the network in `config`, or raises WifiError."""
    down()
    name = require_ready()
    write_private(ACTIVE, config.read_text())
    LOG.unlink(missing_ok=True)
    code, out, err = call(
        "wpa_supplicant", "-B", "-i", name, "-D", "nl80211,wext",
        "-c", str(ACTIVE), "-P", str(WPA_PID), "-f", str(LOG),
    )
    if code:
        raise WifiError(f"Wi-Fi could not start: {(err or out).strip()}")
    label = name_in(ACTIVE)
    deadline = time.monotonic() + JOIN_SECONDS
    while not joined(name):
        log = LOG.read_text(errors="replace") if LOG.exists() else ""
        if "WRONG_KEY" in log:
            raise WifiError(f"The password for {label} is not right.")
        if time.monotonic() > deadline:
            # How a wrong password looks on WPA3 networks.
            if "CTRL-EVENT-AUTH-REJECT" in log or "CTRL-EVENT-SSID-TEMP-DISABLED" in log:
                raise WifiError(f"Could not join {label}. Check the password.")
            raise WifiError(f"Could not reach {label}. Move closer, then try again.")
        time.sleep(0.5)
    call(
        "dhclient", "-1", "-q", "-pf", str(dhcp_pid(name)),
        "-lf", f"/var/lib/dhcp/dhclient.{name}.leases", name, timeout=ADDRESS_SECONDS,
    )
    if not has_address(name):
        raise WifiError(f"Joined {label}, but it did not give this computer an address.")
    return label


def connect(ssid_hex, hidden):
    key = sys.stdin.readline().rstrip("\r\n")
    write_private(TRIAL, config_text(ssid_hex, key, hidden))
    try:
        label = join(TRIAL)
        write_private(SAVED, TRIAL.read_text())
    except WifiError:
        down()
        if SAVED.exists():  # go back to the network that worked before
            try:
                join(SAVED)
            except WifiError:
                down()
        raise
    finally:
        TRIAL.unlink(missing_ok=True)
    print(f"Connected to {label}.")
    if not os.path.ismount(SAVED.parent):
        print("It will be forgotten at restart. Set up storage to keep it.")


def up():
    """Called when a parent turns the network on."""
    if adapter() is None or wired():
        return
    if not SAVED.exists():
        print("Wi-Fi is not set up yet.")
        return
    if ACTIVE.exists() and joined(adapter()) and has_address(adapter()):
        return
    print(f"Connected to {join(SAVED)}.")


def status():
    name = adapter()
    on = bool(name) and ACTIVE.exists() and joined(name) and has_address(name)
    print(json.dumps({
        "adapter": bool(name),
        "network_on": network_on(),
        "wired": wired(),
        "saved": name_in(SAVED),
        "connected": name_in(ACTIVE) if on else None,
    }))


def main():
    args = sys.argv[1:]
    if args == ["status"]:
        status()
    elif args == ["scan"]:
        print(json.dumps(scan()))
    elif args[:1] == ["connect"] and len(args) in (2, 3) and args[2:] in ([], ["hidden"]):
        connect(args[1], len(args) == 3)
    elif args == ["forget"]:
        down()
        SAVED.unlink(missing_ok=True)
        print("The Wi-Fi network was forgotten.")
    elif args == ["up"]:
        up()
    elif args == ["down"]:
        down()
    else:
        sys.exit("usage: wifi.py {status|scan|connect <hex name> [hidden]|forget|up|down}")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except WifiError as exc:
        sys.exit(str(exc))
    except (OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Wi-Fi failed: {exc}")
