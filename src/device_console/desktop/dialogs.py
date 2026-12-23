"""Dialogs: device editor, settings, help viewer, vault passphrase."""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

from .. import helpdocs
from ..core.logging_setup import LEVELS
from ..core.models import SCHEMES, Device, DeviceType
from ..core.settings import THEMES, Settings
from ..core.tree import GROUP, TreeNode
from ..core.vault import Credentials
from .qt_compat import Qt, QtWidgets, exec_dialog, qenum

_OK = qenum(QtWidgets.QDialogButtonBox, "StandardButton", "Ok")
_CANCEL = qenum(QtWidgets.QDialogButtonBox, "StandardButton", "Cancel")
_PASSWORD = qenum(QtWidgets.QLineEdit, "EchoMode", "Password")


def _buttons(dialog: Any) -> Any:
    box = QtWidgets.QDialogButtonBox(_OK | _CANCEL)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box


def group_choices(roots: List[TreeNode]) -> List[Tuple[Optional[str], str]]:
    choices: List[Tuple[Optional[str], str]] = [(None, "(none)")]

    def visit(nodes: List[TreeNode], depth: int) -> None:
        for node in nodes:
            if node.kind == GROUP:
                choices.append((node.id, "    " * depth + node.name))
                visit(node.children, depth + 1)

    visit(roots, 0)
    return choices


class DeviceDialog(QtWidgets.QDialog):
    def __init__(
        self,
        roots: List[TreeNode],
        device: Optional[Device] = None,
        credentials: Optional[Credentials] = None,
        default_group: Optional[str] = None,
        can_store_credentials: bool = True,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit device" if device else "Add device")
        self._device = device
        self.name = QtWidgets.QLineEdit()
        self.type = QtWidgets.QComboBox()
        for item in DeviceType:
            self.type.addItem(item.label, item.value)
        self.host = QtWidgets.QLineEdit()
        self.port = QtWidgets.QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(80)
        self.scheme = QtWidgets.QComboBox()
        self.scheme.addItems(list(SCHEMES))
        self.path = QtWidgets.QLineEdit()
        self.path.setPlaceholderText("/")
        self.group = QtWidgets.QComboBox()
        for group_id, label in group_choices(roots):
            self.group.addItem(label, group_id)
        self.notes = QtWidgets.QPlainTextEdit()
        self.notes.setFixedHeight(70)
        self.username = QtWidgets.QLineEdit()
        self.password = QtWidgets.QLineEdit()
        self.password.setEchoMode(_PASSWORD)
        self.username.setEnabled(can_store_credentials)
        self.password.setEnabled(can_store_credentials)

        form = QtWidgets.QFormLayout()
        form.addRow("Name", self.name)
        form.addRow("Type", self.type)
        form.addRow("Host / IP", self.host)
        form.addRow("Port", self.port)
        form.addRow("Scheme", self.scheme)
        form.addRow("Path", self.path)
        form.addRow("Group", self.group)
        form.addRow("User name", self.username)
        form.addRow("Password", self.password)
        form.addRow("Notes", self.notes)
        self.error = QtWidgets.QLabel()
        self.error.setStyleSheet("color: #d14343")
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error)
        layout.addWidget(_buttons(self))
        self.setMinimumWidth(420)

        if device is not None:
            self.name.setText(device.name)
            self.type.setCurrentIndex(max(0, self.type.findData(device.type.value)))
            self.host.setText(device.host)
            self.port.setValue(device.port)
            self.scheme.setCurrentText(device.scheme)
            self.path.setText(device.path)
            self.notes.setPlainText(device.notes)
            self.group.setCurrentIndex(max(0, self.group.findData(device.group_id)))
        elif default_group is not None:
            self.group.setCurrentIndex(max(0, self.group.findData(default_group)))
        if credentials is not None:
            self.username.setText(credentials.username)
            self.password.setText(credentials.password)

    def accept(self) -> None:
        try:
            self.result_device().validate()
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        super().accept()

    def result_device(self) -> Device:
        device = Device(
            name=self.name.text(),
            host=self.host.text(),
            type=DeviceType(self.type.currentData()),
            port=self.port.value(),
            scheme=self.scheme.currentText(),
            path=self.path.text(),
            group_id=self.group.currentData(),
            notes=self.notes.toPlainText(),
        )
        if self._device is not None:
            device.id = self._device.id
            device.credentials_ref = self._device.credentials_ref
            device.position = self._device.position
        return device

    def result_credentials(self) -> Optional[Credentials]:
        if not self.username.text() and not self.password.text():
            return None
        return Credentials(self.username.text(), self.password.text())


class SettingsDialog(QtWidgets.QDialog):
    def __init__(
        self,
        settings: Settings,
        default_credentials: Optional[Credentials],
        can_store_credentials: bool,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.theme = QtWidgets.QComboBox()
        self.theme.addItems(list(THEMES))
        self.theme.setCurrentText(settings.theme)
        self.level = QtWidgets.QComboBox()
        self.level.addItems(list(LEVELS))
        self.level.setCurrentText(settings.log_level)
        self.log_file = QtWidgets.QLineEdit(settings.log_file)
        self.log_file.setPlaceholderText("(console only)")
        self.timeout = QtWidgets.QSpinBox()
        self.timeout.setRange(1, 600)
        self.timeout.setSuffix(" s")
        self.timeout.setValue(settings.network_timeout)
        self.username = QtWidgets.QLineEdit()
        self.password = QtWidgets.QLineEdit()
        self.password.setEchoMode(_PASSWORD)
        self.username.setEnabled(can_store_credentials)
        self.password.setEnabled(can_store_credentials)
        if default_credentials is not None:
            self.username.setText(default_credentials.username)
            self.password.setText(default_credentials.password)
        form = QtWidgets.QFormLayout()
        form.addRow("Theme", self.theme)
        form.addRow("Log level", self.level)
        form.addRow("Log file", self.log_file)
        form.addRow("Network timeout", self.timeout)
        form.addRow("Default user name", self.username)
        form.addRow("Default password", self.password)
        note = QtWidgets.QLabel(
            "Theme and log settings apply after a restart. "
            "Default credentials are used for devices without their own."
        )
        note.setWordWrap(True)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(_buttons(self))
        self.setMinimumWidth(420)
        self._base = settings

    def result_settings(self) -> Settings:
        return Settings(
            theme=self.theme.currentText(),
            log_level=self.level.currentText(),
            log_file=self.log_file.text().strip(),
            network_timeout=self.timeout.value(),
            discovery=self._base.discovery,
        ).normalised()

    def result_default_credentials(self) -> Optional[Credentials]:
        if not self.username.text():
            return None
        return Credentials(self.username.text(), self.password.text())


class HelpDialog(QtWidgets.QDialog):
    """Searchable viewer for the shipped Markdown help pages."""

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Help")
        self.resize(900, 600)
        self._pages = helpdocs.load_pages()
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search help")
        self.search.setClearButtonEnabled(True)
        self.pages = QtWidgets.QListWidget()
        self.viewer = QtWidgets.QTextBrowser()
        self.viewer.setOpenExternalLinks(True)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self.search)
        left.addWidget(self.pages)
        side = QtWidgets.QWidget()
        side.setLayout(left)
        splitter = QtWidgets.QSplitter()
        splitter.addWidget(side)
        splitter.addWidget(self.viewer)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([260, 640])
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(splitter)
        self.search.textChanged.connect(self._refresh)
        self.pages.currentRowChanged.connect(self._show)
        self._visible: List[helpdocs.HelpPage] = []
        self._refresh("")

    def _refresh(self, query: str) -> None:
        self._visible = helpdocs.search(query, self._pages)
        self.pages.clear()
        for page in self._visible:
            self.pages.addItem(page.title)
        if self._visible:
            self.pages.setCurrentRow(0)
        else:
            self.viewer.setPlainText("No help pages match.")

    def _show(self, row: int) -> None:
        if 0 <= row < len(self._visible):
            self.viewer.setMarkdown(self._visible[row].markdown)
            term = self.search.text().strip().split(" ")[0] if self.search.text().strip() else ""
            if term:
                self.viewer.find(term)

    def open_page(self, slug: str) -> None:
        for row, page in enumerate(self._visible):
            if page.slug == slug:
                self.pages.setCurrentRow(row)


def ask_passphrase(creating: bool, parent: Any = None, error: str = "") -> Optional[str]:
    """Return the passphrase, or None if the user chose to continue without a vault."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle("Create credential vault" if creating else "Unlock credential vault")
    field = QtWidgets.QLineEdit()
    field.setEchoMode(_PASSWORD)
    text = (
        "Choose a passphrase. It encrypts device passwords and cannot be recovered."
        if creating
        else "Enter the vault passphrase."
    )
    label = QtWidgets.QLabel(text + ("\n" + error if error else ""))
    label.setWordWrap(True)
    box = QtWidgets.QDialogButtonBox(_OK | _CANCEL)
    box.button(_CANCEL).setText("Continue without vault")
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    layout = QtWidgets.QVBoxLayout(dialog)
    layout.addWidget(label)
    layout.addWidget(field)
    layout.addWidget(box)
    dialog.setMinimumWidth(380)
    if exec_dialog(dialog) and field.text():
        return str(field.text())
    return None


__all__ = [
    "DeviceDialog",
    "HelpDialog",
    "SettingsDialog",
    "Qt",
    "ask_passphrase",
]
