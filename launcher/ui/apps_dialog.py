"""Lets a parent choose which apps the main screen shows.

UI only: parental-tools/familyos-apps keeps the choice. `run` is
ParentPanel.run_waiting, which supplies the verified parent password.
"""
import json
from pathlib import Path

from PyQt5.QtCore import QSize
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

INSTALL_ROOT = Path(__file__).resolve().parent.parent.parent


class AppsDialog(QDialog):
    def __init__(self, parent, run):
        super().__init__(parent)
        self.setWindowTitle("Apps on the Main Screen")
        self._run = run
        self._boxes = []

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Tick the apps your child can see:"))
        self._box_layout = QVBoxLayout()
        layout.addLayout(self._box_layout)
        layout.addStretch()

        bottom_row = QHBoxLayout()
        for text, slot in (("Save", self._save), ("Cancel", self.reject)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            bottom_row.addWidget(button)
        layout.addLayout(bottom_row)

    def load(self) -> bool:
        code, out, err = self._run("Loading...", "familyos-apps", "list")
        try:
            apps = json.loads(out) if code == 0 else None
        except ValueError:
            apps = None
        if apps is None:
            QMessageBox.warning(self, "Failed", err.strip() or "Could not load the apps.")
            return False
        for app in apps:
            box = QCheckBox(app["name"])
            box.setIcon(QIcon(str(INSTALL_ROOT / app["icon"])))
            box.setIconSize(QSize(40, 40))
            box.setChecked(app["shown"])
            self._box_layout.addWidget(box)
            self._boxes.append((app["name"], box))
        return True

    def _save(self) -> None:
        names = [name for name, box in self._boxes if box.isChecked()]
        code, out, err = self._run("Saving...", "familyos-apps", "show", *names)
        if code != 0:
            QMessageBox.warning(self, "Failed", err.strip() or "Could not save.")
            return
        QMessageBox.information(self, "Done", out.strip() or "Done.")
        self.accept()
