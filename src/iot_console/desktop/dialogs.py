"""Dialogs: device editor, settings, help viewer, vault passphrase."""

from __future__ import annotations

import threading
from typing import Any, Callable, List, Optional, Tuple

from .. import helpdocs
from ..core.discovery import DiscoveryUnavailable, Found, discover
from ..core.identify import Identity, ResolveError, resolve_identity
from ..core.logging_setup import LEVELS
from ..core.models import SCHEMES, Device, DeviceType
from ..core.scan import local_subnet, parse_subnet, scan_subnet
from ..core.settings import THEMES, Settings
from ..core.tree import GROUP, TreeNode
from ..core.vault import Credentials
from .qt_compat import Qt, QtCore, QtWidgets, Signal, exec_dialog, qenum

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


class BackgroundTask(QtCore.QObject):
    """Runs one function on a thread and reports back on the UI thread."""

    finished = Signal(object, str)

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)

    def start(self, work: Callable[[], Any]) -> None:
        threading.Thread(target=self._run, args=(work,), daemon=True).start()

    def _run(self, work: Callable[[], Any]) -> None:
        try:
            result, error = work(), ""
        except (ResolveError, DiscoveryUnavailable) as exc:
            result, error = None, str(exc)
        try:
            self.finished.emit(result, error)
        except RuntimeError:
            return  # the dialog was closed while the work was running


class DeviceDialog(QtWidgets.QDialog):
    def __init__(
        self,
        roots: List[TreeNode],
        device: Optional[Device] = None,
        credentials: Optional[Credentials] = None,
        default_group: Optional[str] = None,
        can_store_credentials: bool = True,
        parent: Any = None,
        timeout: float = 4.0,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit device" if device else "Add device")
        self._device = device
        self._timeout = timeout
        self._task = BackgroundTask(self)
        self._task.finished.connect(self._on_resolved)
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
        self.resolve_button = QtWidgets.QPushButton("Resolve hostname")
        self.resolve_button.setToolTip("Ask the device for its hostname, type and name")
        self.resolve_button.clicked.connect(self._resolve)
        host_row = QtWidgets.QHBoxLayout()
        host_row.addWidget(self.host, 1)
        host_row.addWidget(self.resolve_button)
        form.addRow("Host / IP", host_row)
        self.resolved = QtWidgets.QLabel()
        self.resolved.setWordWrap(True)
        form.addRow("", self.resolved)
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

    def _resolve(self) -> None:
        host = self.host.text().strip()
        if not host:
            self.resolved.setText("Type an IP address first.")
            return
        port = self.port.value()
        scheme = self.scheme.currentText()
        credentials = self.result_credentials()
        timeout = self._timeout
        self.resolve_button.setEnabled(False)
        self.resolved.setText("Asking {} ...".format(host))
        self._task.start(lambda: resolve_identity(host, port, scheme, timeout, credentials))

    def _on_resolved(self, identity: Optional[Identity], error: str) -> None:
        self.resolve_button.setEnabled(True)
        if identity is None:
            self.resolved.setText(error or "No answer.")
            return
        parts = ["Hostname: {}".format(identity.hostname or "(unknown)")]
        if identity.type != DeviceType.GENERIC:
            parts.append("type {}".format(identity.type.label))
            self.type.setCurrentIndex(max(0, self.type.findData(identity.type.value)))
        if identity.name:
            parts.append('name "{}"'.format(identity.name))
        suggestion = identity.name or identity.hostname
        if suggestion and not self.name.text().strip():
            self.name.setText(suggestion)
        self.resolved.setText(", ".join(parts) + " (" + identity.source + ")")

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


class DiscoveryDialog(QtWidgets.QDialog):
    """Scan the network with mDNS and let the user pick devices to add."""

    def __init__(
        self,
        roots: List[TreeNode],
        known_hosts: List[str],
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Discover devices")
        self._known = set(known_hosts)
        self._found: List[Found] = []
        self._task = BackgroundTask(self)
        self._task.finished.connect(self._on_done)
        self.status = QtWidgets.QLabel("Click Scan to look for WLED, Tasmota, ESPHome and Shelly devices.")
        self.status.setWordWrap(True)
        self.list = QtWidgets.QListWidget()
        self.scan_button = QtWidgets.QPushButton("Scan")
        self.scan_button.clicked.connect(self._scan)
        self.group = QtWidgets.QComboBox()
        for group_id, label in group_choices(roots):
            self.group.addItem(label, group_id)
        bottom = QtWidgets.QHBoxLayout()
        bottom.addWidget(QtWidgets.QLabel("Add to group"))
        bottom.addWidget(self.group, 1)
        bottom.addWidget(self.scan_button)
        box = QtWidgets.QDialogButtonBox(_OK | _CANCEL)
        box.button(_OK).setText("Add selected")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addWidget(self.list)
        layout.addLayout(bottom)
        layout.addWidget(box)
        self._layout = layout
        self.resize(520, 420)

    def _scan(self) -> None:
        self.scan_button.setEnabled(False)
        self.list.clear()
        self.status.setText("Scanning for a few seconds ...")
        self._task.start(discover)

    def _on_done(self, found: Optional[List[Found]], error: str) -> None:
        self.scan_button.setEnabled(True)
        self.list.clear()
        self._found = list(found or [])
        if error:
            self.status.setText(error)
            return
        checked = qenum(Qt, "CheckState", "Checked")
        unchecked = qenum(Qt, "CheckState", "Unchecked")
        for item in self._found:
            known = item.host in self._known
            label = "{}   {}:{}   {}".format(item.name, item.host, item.port, item.type.label)
            if known:
                label += "   (already added)"
            row = QtWidgets.QListWidgetItem(label)
            flags = row.flags() | qenum(Qt, "ItemFlag", "ItemIsUserCheckable")
            if known:
                flags = flags & ~qenum(Qt, "ItemFlag", "ItemIsEnabled")
            row.setFlags(flags)
            row.setCheckState(unchecked if known else checked)
            self.list.addItem(row)
        self.status.setText("Found {} device(s).".format(len(self._found)) if self._found else "No devices found.")

    def selected(self) -> List[Found]:
        checked = qenum(Qt, "CheckState", "Checked")
        chosen: List[Found] = []
        for row in range(self.list.count()):
            if self.list.item(row).checkState() == checked:
                chosen.append(self._found[row])
        return chosen

    def selected_group(self) -> Optional[str]:
        value = self.group.currentData()
        return None if value is None else str(value)


class ScanDialog(DiscoveryDialog):
    """Probe every address in a subnet and identify what answers."""

    progress = Signal(int, int)

    def __init__(
        self,
        roots: List[TreeNode],
        known_hosts: List[str],
        default_group: Optional[str] = None,
        parent: Any = None,
    ) -> None:
        super().__init__(roots, known_hosts, parent)
        self.setWindowTitle("Scan network")
        self.status.setText("Enter a subnet and click Scan. Devices with a web page on port 80 are identified.")
        self.subnet = QtWidgets.QLineEdit(local_subnet())
        self.subnet.setPlaceholderText("192.168.1.0/24")
        self.bar = QtWidgets.QProgressBar()
        self.bar.setVisible(False)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Subnet"))
        row.addWidget(self.subnet, 1)
        self._layout.insertLayout(1, row)
        self._layout.insertWidget(2, self.bar)
        self.progress.connect(self._on_progress)
        self._cancel = threading.Event()
        if default_group is not None:
            self.group.setCurrentIndex(max(0, self.group.findData(default_group)))

    def _scan(self) -> None:
        subnet = self.subnet.text()
        try:
            scan_subnet_hosts = len(parse_subnet(subnet))
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self._cancel = threading.Event()
        cancel = self._cancel
        self.scan_button.setEnabled(False)
        self.list.clear()
        self.bar.setRange(0, scan_subnet_hosts)
        self.bar.setValue(0)
        self.bar.setVisible(True)
        self.status.setText("Scanning {} addresses ...".format(scan_subnet_hosts))
        self._task.start(lambda: scan_subnet(subnet, self._emit_progress, cancel))

    def _emit_progress(self, done: int, total: int) -> None:
        try:
            self.progress.emit(done, total)
        except RuntimeError:
            return

    def _on_progress(self, done: int, total: int) -> None:
        self.bar.setRange(0, total)
        self.bar.setValue(done)

    def _on_done(self, found: Optional[List[Found]], error: str) -> None:
        self.bar.setVisible(False)
        super()._on_done(found, error)

    def done(self, result: int) -> None:
        self._cancel.set()
        super().done(result)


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
    "DiscoveryDialog",
    "ScanDialog",
    "HelpDialog",
    "SettingsDialog",
    "Qt",
    "ask_passphrase",
]
