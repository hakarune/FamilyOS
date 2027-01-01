"""Adds videos/music from a USB drive to the media folder, or removes them.

UI only: parental-tools/familyos-media finds the drives, copies and
deletes. `run` is ParentPanel.run_waiting, which supplies the verified
parent password.
"""
import json

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)


def _size(count: int) -> str:
    return f"{count / 1e9:.1f} GB" if count >= 1e9 else f"{max(count / 1e6, 0.1):.1f} MB"


class MediaDialog(QDialog):
    def __init__(self, parent, run):
        super().__init__(parent)
        self.setWindowTitle("Videos and Music")
        self._run = run

        layout = QVBoxLayout(self)
        self._usb_label = QLabel()
        self._usb_label.setWordWrap(True)
        layout.addWidget(self._usb_label)
        self._usb_list = QListWidget()
        layout.addWidget(self._usb_list, 2)

        usb_row = QHBoxLayout()
        for text, slot in (
            ("Look for USB Drive Again", self.refresh),
            ("Select All", self._select_all),
            ("Add Selected", self._add),
        ):
            button = QPushButton(text)
            button.clicked.connect(slot)
            usb_row.addWidget(button)
        layout.addLayout(usb_row)

        self._library_label = QLabel()
        self._library_label.setWordWrap(True)
        layout.addWidget(self._library_label)
        self._library = QListWidget()
        layout.addWidget(self._library, 1)

        bottom_row = QHBoxLayout()
        remove_button = QPushButton("Remove Selected")
        remove_button.clicked.connect(self._remove)
        bottom_row.addWidget(remove_button)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        bottom_row.addWidget(close_button)
        layout.addLayout(bottom_row)

    def refresh(self) -> None:
        code, out, err = self._run("Looking for videos and music...", "familyos-media", "list")
        self._usb_list.clear()
        self._library.clear()
        try:
            data = json.loads(out) if code == 0 else None
        except ValueError:
            data = None
        if data is None:
            self._usb_label.setText("Could not look for USB drives.")
            QMessageBox.warning(self, "Failed", err.strip() or "Could not look for USB drives.")
            return

        problems = []
        for drive in data["drives"]:
            if drive.get("error"):
                problems.append(f"{drive['name']} could not be read.")
            for file in drive["files"]:
                item = QListWidgetItem(f"{file['path']}   ({_size(file['size'])}, {drive['name']})")
                item.setData(Qt.UserRole, (drive["device"], file["path"]))
                self._add_checkable(self._usb_list, item)
        if not data["drives"]:
            text = "No USB drive found. Plug one in, then press Look for USB Drive Again."
        elif not self._usb_list.count() and not problems:
            text = "No videos or music found on the USB drive."
        else:
            text = " ".join(["On the USB drive:"] + problems)
        self._usb_label.setText(text)

        for name in data["library"]:
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, name)
            self._add_checkable(self._library, item)
        note = "" if data["persistent"] else " (erased at restart - set up storage to keep them)"
        self._library_label.setText(f"In the Media Player{note}:")

    @staticmethod
    def _add_checkable(widget: QListWidget, item: QListWidgetItem) -> None:
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
        item.setCheckState(Qt.Unchecked)
        widget.addItem(item)

    @staticmethod
    def _checked(widget: QListWidget) -> list:
        items = (widget.item(i) for i in range(widget.count()))
        return [i.data(Qt.UserRole) for i in items if i.checkState() == Qt.Checked]

    def _select_all(self) -> None:
        for i in range(self._usb_list.count()):
            self._usb_list.item(i).setCheckState(Qt.Checked)

    def _add(self) -> None:
        by_drive = {}
        for device, path in self._checked(self._usb_list):
            by_drive.setdefault(device, []).append(path)
        if not by_drive:
            QMessageBox.information(self, "Nothing selected", "Tick the files to add first.")
            return
        for device, paths in by_drive.items():
            if not self._report(self._run(
                "Copying. Please don't unplug the USB drive...",
                "familyos-media", "add", device, *paths,
            )):
                break
        self.refresh()

    def _remove(self) -> None:
        names = self._checked(self._library)
        if not names:
            QMessageBox.information(self, "Nothing selected", "Tick the files to remove first.")
            return
        question = f"Remove {len(names)} file(s) from the Media Player?"
        if QMessageBox.question(self, "Remove", question) != QMessageBox.Yes:
            return
        self._report(self._run("Removing...", "familyos-media", "remove", *names))
        self.refresh()

    def _report(self, result) -> bool:
        code, out, err = result
        if code == 0:
            QMessageBox.information(self, "Done", out.strip() or "Done.")
        else:
            QMessageBox.warning(self, "Failed", err.strip() or "That didn't work.")
        return code == 0
