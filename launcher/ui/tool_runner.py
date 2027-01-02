"""Runs the privileged parental-tools scripts for the parent screens."""
import json
from pathlib import Path

from PyQt5.QtCore import QEventLoop, QProcess, Qt
from PyQt5.QtWidgets import QInputDialog, QMessageBox, QProgressDialog

# The exact path the sudoers rule allows - not the parental-tools/ source
# layout, and not relative to the launcher.
TOOLS_BIN_DIR = Path("/usr/local/bin")


def run_tool(parent, password: str, message: str, script_name: str, *args: str, extra: str = ""):
    """Runs a tool that may take minutes (copying, formatting) behind a
    wait message. Returns (exit code, stdout, stderr).

    The password goes to the script's stdin, never its arguments, where
    `ps` would show it. `extra` is sent after it, for scripts that read a
    second line.
    """
    process = QProcess(parent)
    process.start("sudo", [str(TOOLS_BIN_DIR / script_name), *args])
    if not process.waitForStarted():
        return 1, "", f"Could not run {script_name}."
    process.write((password + "\n" + extra).encode())
    process.closeWriteChannel()

    # No cancel button, and input is ignored meanwhile: stopping half way
    # through a copy or format is never what a parent wants.
    wait = QProgressDialog(message, "", 0, 0, parent)
    wait.setCancelButton(None)
    wait.setWindowModality(Qt.ApplicationModal)
    wait.show()
    loop = QEventLoop()
    process.finished.connect(loop.quit)
    if process.state() != QProcess.NotRunning:
        loop.exec_(QEventLoop.ExcludeUserInputEvents)
    wait.close()
    code = process.exitCode() if process.exitStatus() == QProcess.NormalExit else 1
    return (
        code,
        bytes(process.readAllStandardOutput()).decode(errors="replace"),
        bytes(process.readAllStandardError()).decode(errors="replace"),
    )


def set_up_storage(parent, run) -> bool:
    """Walks a parent through familyos-storage. `run` is run_tool with the
    password filled in. True once storage is waiting for a restart.
    """
    code, out, err = run("Checking drives...", "familyos-storage", "list")
    try:
        data = json.loads(out) if code == 0 else None
    except ValueError:
        data = None
    if data is None:
        QMessageBox.warning(parent, "Failed", err.strip() or "Could not check the drives.")
        return False
    if data["active"]:
        QMessageBox.information(
            parent, "Storage", "Storage is already working. Settings and media are kept."
        )
        return False
    if data["created"]:
        QMessageBox.information(
            parent, "Storage",
            "Storage is set up. Restart now to start using it - changes made before "
            "restarting are not kept.",
        )
        return True
    if not data["offers"]:
        QMessageBox.information(
            parent, "Storage",
            "No free space was found. Use a FamilyOS USB stick that is larger than "
            "2 GB, or plug in a completely blank drive.",
        )
        return False
    labels = [offer["text"] for offer in data["offers"]]
    label, accepted = QInputDialog.getItem(
        parent, "Set Up Storage",
        "Nothing is erased: only unused space is offered.\nKeep settings and media on:",
        labels, 0, False,
    )
    if not accepted:
        return False
    device = data["offers"][labels.index(label)]["device"]
    code, out, err = run(
        "Setting up storage. Please don't turn off or unplug...",
        "familyos-storage", "setup", device,
    )
    if code != 0:
        QMessageBox.warning(parent, "Failed", err.strip() or "Could not set up storage.")
        return False
    QMessageBox.information(parent, "Done", out.strip())
    return True
