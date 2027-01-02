"""First-start screen: replaces the public default password, then offers
storage so the new one is kept.

Shown before the children's screen for as long as the default password
still works. Without storage that is every start, because the new
password is forgotten at restart.
"""
import subprocess
from functools import partial
from pathlib import Path

from PyQt5.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.tool_runner import TOOLS_BIN_DIR, run_tool, set_up_storage

DEFAULT_PASSWORD = "FamilyOS"  # public: see the README
MIN_PASSWORD_LENGTH = 8  # also enforced by familyos-set-password
RELEASE_MARKER = Path("/etc/familyos-release")
# Written by familyos-set-password once a parent chooses a password.
SAVED_PASSWORD = Path("/var/lib/familyos/parent-password.hash")


def needs_first_start() -> bool:
    if not RELEASE_MARKER.exists() or SAVED_PASSWORD.exists():
        return False
    try:
        # Fails on an image built with a private starting password.
        return subprocess.run(
            ["sudo", str(TOOLS_BIN_DIR / "familyos-verify-auth")],
            input=DEFAULT_PASSWORD, text=True, capture_output=True, timeout=15, check=False,
        ).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class FirstStart(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to FamilyOS")
        self._password = DEFAULT_PASSWORD
        outer = QHBoxLayout(self)
        self._pages = QStackedWidget()
        self._pages.setMaximumWidth(640)
        outer.addWidget(self._pages)
        self._pages.addWidget(self._password_page())
        self._pages.addWidget(self._storage_page())
        self._new.setFocus()

    def reject(self) -> None:
        pass  # Escape must not skip this

    @staticmethod
    def _page(title: str, text: str):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch()
        heading = QLabel(title)
        heading.setStyleSheet("font-size: 24px; font-weight: bold;")
        layout.addWidget(heading)
        body = QLabel(text)
        body.setWordWrap(True)
        layout.addWidget(body)
        layout.addSpacing(12)
        return page, layout

    @staticmethod
    def _button(layout, text: str, slot) -> QPushButton:
        button = QPushButton(text)
        # Otherwise Enter in a text box presses the first button.
        button.setAutoDefault(False)
        button.clicked.connect(slot)
        layout.addWidget(button)
        return button

    def _password_page(self) -> QWidget:
        page, layout = self._page(
            "Welcome, parents!",
            "Choose your own parent password. It protects the internet switch, allowed "
            "websites and other settings. Use at least 8 characters, and write it down: "
            "it can't be looked up later.",
        )
        layout.addWidget(QLabel("New password:"))
        self._new = QLineEdit()
        self._new.setEchoMode(QLineEdit.Password)
        layout.addWidget(self._new)
        layout.addWidget(QLabel("Type it again:"))
        self._again = QLineEdit()
        self._again.setEchoMode(QLineEdit.Password)
        layout.addWidget(self._again)
        layout.addSpacing(12)
        self._new.returnPressed.connect(self._again.setFocus)
        self._again.returnPressed.connect(self._save_password)
        self._button(layout, "Save Password", self._save_password)
        self._button(layout, "Not Now", self._skip)
        layout.addStretch()
        return page

    def _storage_page(self) -> QWidget:
        page, layout = self._page(
            "Keep your settings",
            "Your password is saved until this computer restarts. Set up storage to keep "
            "it, along with your other settings, videos and music.\n\nNothing is erased: "
            "only unused space on the FamilyOS drive, or a completely blank drive, is used.",
        )
        self._button(layout, "Set Up Storage", self._storage)
        self._button(layout, "Not Now", self.accept)
        layout.addStretch()
        return page

    def _save_password(self) -> None:
        new = self._new.text()
        if len(new) < MIN_PASSWORD_LENGTH:
            QMessageBox.warning(self, "Too short", "Use at least 8 characters.")
            return
        if new != self._again.text():
            QMessageBox.warning(self, "Doesn't match", "The two passwords are different.")
            return
        code, _, err = run_tool(
            self, self._password, "Saving...", "familyos-set-password", extra=new + "\n"
        )
        if code != 0:
            QMessageBox.warning(self, "Failed", err.strip() or "Could not save the password.")
            return
        self._password = new
        self._new.clear()
        self._again.clear()
        if Path("/var/lib/familyos").is_mount():  # storage already works
            QMessageBox.information(self, "Done", "Your password is saved.")
            self.accept()
        else:
            self._pages.setCurrentIndex(1)

    def _skip(self) -> None:
        answer = QMessageBox.question(
            self, "Not now?",
            "Until you choose a password, anyone can open the parent settings: the "
            "starting password is public. You will be asked again next time.\n\n"
            "Continue without a password of your own?",
        )
        if answer == QMessageBox.Yes:
            self.accept()

    def _storage(self) -> None:
        run = partial(run_tool, self, self._password)
        if set_up_storage(self, run):
            run("Restarting...", "familyos-power", "reboot")
            self.accept()
