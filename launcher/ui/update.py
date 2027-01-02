"""Looks for a newer FamilyOS and installs it.

UI only: parental-tools/familyos-update does the work.
"""
import json

from PyQt5.QtCore import QEventLoop, QProcess, Qt
from PyQt5.QtWidgets import QMessageBox, QProgressDialog

from ui.tool_runner import TOOLS_BIN_DIR


def update_familyos(parent, password: str, run) -> bool:
    """`run` is ParentPanel.run_waiting. True once the parent asks to restart."""
    code, out, err = run("Looking for updates...", "familyos-update", "check")
    try:
        data = json.loads(out) if code == 0 else None
    except ValueError:
        data = None
    if data is None:
        QMessageBox.warning(parent, "Update", err.strip() or "Could not look for updates.")
        return False
    if data["ready"]:
        return _ask_restart(parent, data["latest"])
    if not data["available"]:
        QMessageBox.information(
            parent, "Update", f"FamilyOS is up to date (version {data['current']})."
        )
        return False

    have = f"You have version {data['current']}." if data["current"] else "You have a test version."
    question = (
        f"FamilyOS {data['latest']} is available. {have}\n\n"
        f"It downloads {data['size']}, which can take from ten minutes to over an hour. "
        "FamilyOS can't be used until it finishes. Keep the computer plugged in.\n\n"
        f"{data['kept']} Update now?"
    )
    if QMessageBox.question(parent, "Update", question) != QMessageBox.Yes:
        return False

    code, err = _install(parent, password)
    if code != 0:
        QMessageBox.warning(parent, "Update", err.strip() or "The update did not finish.")
        return False
    return _ask_restart(parent, data["latest"])


def _ask_restart(parent, version: str) -> bool:
    return QMessageBox.question(
        parent, "Update", f"FamilyOS {version} is installed. Restart now to start using it?"
    ) == QMessageBox.Yes


def _install(parent, password: str):
    process = QProcess(parent)
    process.start("sudo", [str(TOOLS_BIN_DIR / "familyos-update"), "install"])
    if not process.waitForStarted():
        return 1, "Could not run familyos-update."
    # Left open afterwards: "cancel" goes the same way.
    process.write((password + "\n").encode())

    dialog = QProgressDialog(
        "Updating FamilyOS. Please don't unplug the USB stick...", "Cancel", 0, 100, parent
    )
    dialog.setWindowModality(Qt.ApplicationModal)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    dialog.setMinimumDuration(0)

    def show_progress():
        while process.canReadLine():
            line = bytes(process.readLine()).strip()
            if line.isdigit() and not dialog.wasCanceled():
                dialog.setValue(int(line))

    def cancel():
        process.write(b"cancel\n")
        # Cancelling hides the dialog; keep the screen busy until the tool
        # has really stopped.
        dialog.setLabelText("Stopping...")
        dialog.setCancelButton(None)
        dialog.show()

    process.readyReadStandardOutput.connect(show_progress)
    dialog.canceled.connect(cancel)
    dialog.show()
    loop = QEventLoop()
    process.finished.connect(loop.quit)
    if process.state() != QProcess.NotRunning:
        loop.exec_()
    dialog.canceled.disconnect(cancel)
    dialog.close()
    code = process.exitCode() if process.exitStatus() == QProcess.NormalExit else 1
    return code, bytes(process.readAllStandardError()).decode(errors="replace")
