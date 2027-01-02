"""Chooses and joins a Wi-Fi network.

Only opened while a parent has the network on. `run` is
ParentPanel.run_waiting; parental-tools/familyos-wifi does the work.
"""
import json

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)


def _strength(signal: float) -> str:
    return "strong" if signal >= -60 else "good" if signal >= -72 else "weak"


class WifiDialog(QDialog):
    def __init__(self, parent, run):
        super().__init__(parent)
        self.setWindowTitle("Wi-Fi")
        self._run = run

        layout = QVBoxLayout(self)
        self._status = QLabel()
        self._status.setWordWrap(True)
        layout.addWidget(self._status)
        self._list = QListWidget()
        self._list.currentItemChanged.connect(self._selected)
        self._list.itemClicked.connect(self._clicked)
        layout.addWidget(self._list, 1)

        self._name = QLineEdit()
        self._name.setPlaceholderText("Name of the hidden network")
        layout.addWidget(self._name)
        self._key = QLineEdit()
        self._key.setEchoMode(QLineEdit.Password)
        self._key.setPlaceholderText("Wi-Fi password")
        self._key.returnPressed.connect(self._connect)
        layout.addWidget(self._key)
        show = QCheckBox("Show password")
        show.toggled.connect(
            lambda on: self._key.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
        )
        layout.addWidget(show)

        row = QHBoxLayout()
        for text, slot in (
            ("Save and Connect", self._connect),
            ("Look Again", self.refresh),
            ("Forget Saved Network", self._forget),
            ("Close", self.accept),
        ):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            row.addWidget(button)
        layout.addLayout(row)
        self._selected(None)

    def refresh(self) -> None:
        self._show_status()
        code, out, err = self._run("Looking for Wi-Fi networks...", "familyos-wifi", "scan")
        self._list.clear()
        try:
            networks = json.loads(out) if code == 0 else []
        except ValueError:
            networks = []
        if code != 0:
            QMessageBox.warning(self, "Wi-Fi", err.strip() or "Could not look for Wi-Fi networks.")
        for network in networks:
            notes = [_strength(network["signal"])]
            if network["security"] == "open":
                notes.append("no password")
            elif network["security"] == "unsupported":
                notes.append("not supported")
            item = QListWidgetItem(f"{network['name']}   ({', '.join(notes)})")
            item.setData(Qt.UserRole, network)
            if network["security"] == "unsupported":
                item.setFlags(Qt.NoItemFlags)
            self._list.addItem(item)
        hidden = QListWidgetItem("Hidden network (type its name)")
        hidden.setData(Qt.UserRole, {"id": None, "security": "password"})
        self._list.addItem(hidden)

    def _show_status(self) -> None:
        code, out, _ = self._run("Checking Wi-Fi...", "familyos-wifi", "status")
        try:
            data = json.loads(out) if code == 0 else {}
        except ValueError:
            data = {}
        if data.get("connected"):
            text = f"Connected to {data['connected']}."
        elif data.get("saved"):
            text = f"Not connected. Saved network: {data['saved']}."
        else:
            text = "Choose your Wi-Fi network, then press Save and Connect."
        self._status.setText(text)

    def _selected(self, item, _previous=None) -> None:
        network = item.data(Qt.UserRole) if item else None
        self._name.setVisible(bool(network) and network["id"] is None)
        self._key.setEnabled(bool(network) and network["security"] == "password")
        self._key.clear()

    def _clicked(self, item) -> None:
        # On click, not in _selected: the press that selects an item gives
        # the list the focus afterwards, and arrow keys need it to stay there.
        network = item.data(Qt.UserRole)
        if network["security"] != "unsupported":
            (self._name if network["id"] is None else self._key).setFocus()

    def _connect(self) -> None:
        item = self._list.currentItem()
        network = item.data(Qt.UserRole) if item else None
        if not network:
            QMessageBox.information(self, "Wi-Fi", "Choose a network first.")
            return
        args = [network["id"]]
        if network["id"] is None:
            name = self._name.text().strip()
            if not name:
                QMessageBox.information(self, "Wi-Fi", "Type the network's name first.")
                return
            args = [name.encode().hex(), "hidden"]
        key = self._key.text()
        if network["security"] == "password" and network["id"] and not key:
            QMessageBox.information(self, "Wi-Fi", "Type the Wi-Fi password first.")
            return
        code, out, err = self._run(
            "Connecting. This can take up to a minute...",
            "familyos-wifi", "connect", *args, extra=key + "\n",
        )
        if code == 0:
            QMessageBox.information(self, "Wi-Fi", out.strip())
            self.accept()
        else:
            QMessageBox.warning(self, "Wi-Fi", err.strip() or "Could not connect.")
            self._show_status()

    def _forget(self) -> None:
        code, out, err = self._run("Forgetting...", "familyos-wifi", "forget")
        QMessageBox.information(self, "Wi-Fi", (out if code == 0 else err).strip())
        self._show_status()
