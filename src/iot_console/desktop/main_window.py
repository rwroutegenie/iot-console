"""Main window: tree on the left, embedded browser on the right."""

from __future__ import annotations

import logging
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .. import __version__
from ..core.identify import Identity, ResolveError, resolve_identity
from ..core.models import Device, DeviceType
from ..core.reachability import ReachResult, check_device
from ..core.settings import Settings, SettingsFile
from ..core.store import DeviceStore, NotFoundError
from ..core.tree import DEVICE, GROUP, TreeService
from ..core.vault import Credentials, CredentialVault, PassphraseVault
from .browser_pane import BrowserPane
from .dialogs import BackgroundTask, DeviceDialog, DiscoveryDialog, HelpDialog, ScanDialog, SettingsDialog
from .qt_compat import (
    QAction,
    QShortcut,
    QtCore,
    QtGui,
    QtWidgets,
    Signal,
    exec_dialog,
    exec_menu,
    qenum,
)
from .tree_widget import DeviceTreeModel, DeviceTreeView

STATE_REFRESH_MS = 60_000

log = logging.getLogger("iot_console.desktop")


class StatusChecker(QtCore.QObject):
    """Runs reachability checks off the UI thread."""

    finished = Signal(str, object)

    def __init__(self, timeout: float, parent: Any = None) -> None:
        super().__init__(parent)
        self._timeout = timeout
        self._pool = ThreadPoolExecutor(max_workers=8)

    def check(self, device: Device) -> None:
        self._pool.submit(self._run, device)

    def _run(self, device: Device) -> None:
        result = check_device(device, self._timeout)
        self.finished.emit(device.id, result)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False)


DetectJob = Tuple[Device, Optional[Credentials]]


def detect_all(jobs: List[DetectJob], timeout: float) -> Dict[str, Identity]:
    """Ask several devices what they are. Those that cannot be identified are left out."""

    def ask(job: DetectJob) -> Tuple[str, Optional[Identity]]:
        device, credentials = job
        try:
            identity = resolve_identity(device.host, device.port, device.scheme, timeout, credentials)
        except ResolveError as exc:
            log.info("%s: type unknown: %s", device.host, exc)
            return device.id, None
        return device.id, identity

    with ThreadPoolExecutor(max_workers=16) as pool:
        answers = list(pool.map(ask, jobs))
    found: Dict[str, Identity] = {}
    for device_id, identity in answers:
        if identity is not None and identity.type != DeviceType.GENERIC:
            found[device_id] = identity
    return found


class MainWindow(QtWidgets.QMainWindow):
    def __init__(
        self,
        store: DeviceStore,
        vault: CredentialVault,
        settings: Settings,
        settings_file: SettingsFile,
        data_dir: Path,
    ) -> None:
        super().__init__()
        self.store = store
        self.vault = vault
        self.settings = settings
        self.settings_file = settings_file
        self.tree = TreeService(store)
        self.states: Dict[str, str] = {}
        self.setWindowTitle("IoT Console")
        self.resize(1300, 800)

        self.model = DeviceTreeModel()
        self.view = DeviceTreeView()
        self.view.setModel(self.model)
        self.browser = BrowserPane(data_dir / "webprofiles")
        splitter = QtWidgets.QSplitter()
        splitter.addWidget(self.view)
        splitter.addWidget(self.browser)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([320, 980])
        self.setCentralWidget(splitter)

        self.connection_label = QtWidgets.QLabel("Not connected")
        self.check_label = QtWidgets.QLabel("No status check yet")
        self.statusBar().addWidget(self.connection_label, 1)
        self.statusBar().addPermanentWidget(self.check_label)

        self.checker = StatusChecker(min(float(settings.network_timeout), 3.0), self)
        self.checker.finished.connect(self._on_checked)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.refresh_all_status)
        self.timer.start(STATE_REFRESH_MS)

        self._detect_task = BackgroundTask(self)
        self._detect_task.finished.connect(self._on_detected)
        self._detect_count = 0

        self._build_menus()
        self.view.doubleClicked.connect(self._on_double_click)
        self.view.customContextMenuRequested.connect(self._on_context_menu)
        self.view.dropped.connect(self._on_dropped)
        self.view.clicked.connect(self._on_clicked)
        self.browser.connection_changed.connect(self._on_connection_changed)
        self.browser.status_message.connect(lambda text: self.statusBar().showMessage(text, 30_000))
        self.reload_tree()
        self.refresh_all_status()

    # ----- menus and shortcuts -----

    def _action(self, text: str, shortcut: Optional[str], slot: Any) -> Any:
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(QtGui.QKeySequence(shortcut))
        action.triggered.connect(lambda _checked=False: slot())
        return action

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(self._action("New &device...", "Ctrl+N", lambda: self.edit_device(None)))
        file_menu.addAction(self._action("New &group...", "Ctrl+Shift+N", lambda: self.add_group(None)))
        file_menu.addAction(self._action("Disc&over devices...", "Ctrl+Shift+D", self.discover_devices))
        file_menu.addAction(self._action("Scan &network...", "Ctrl+Shift+S", lambda: self.scan_network(None)))
        file_menu.addSeparator()
        file_menu.addAction(self._action("&Settings...", "Ctrl+,", self.show_settings))
        file_menu.addSeparator()
        file_menu.addAction(self._action("&Quit", "Ctrl+Q", self.close))

        device_menu = self.menuBar().addMenu("&Device")
        device_menu.addAction(self._action("&Connect", "Return", self.connect_selected))
        device_menu.addAction(self._action("D&isconnect", "Ctrl+D", self.disconnect_selected))
        device_menu.addAction(self._action("Open in e&xternal browser", "Ctrl+E", self.open_external))
        device_menu.addAction(self._action("&Refresh status", "Ctrl+R", self.refresh_selected))
        device_menu.addAction(self._action("Detect &type", None, self.detect_selected))
        device_menu.addAction(self._action("Detect types of all &Generic devices", None, self.detect_generic))
        device_menu.addSeparator()
        device_menu.addAction(self._action("&Edit...", "F4", self.edit_selected))
        device_menu.addAction(self._action("Re&name...", "F2", self.rename_selected))
        device_menu.addAction(self._action("De&lete", "Delete", self.delete_selected))

        view_menu = self.menuBar().addMenu("&View")
        view_menu.addAction(self._action("&Back", "Alt+Left", self.browser.back))
        view_menu.addAction(self._action("&Forward", "Alt+Right", self.browser.forward))
        view_menu.addAction(self._action("&Reload", "F5", self.browser.reload))
        view_menu.addAction(self._action("Address &bar", "Ctrl+L", self.browser.focus_address))

        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction(self._action("Help &contents", "F1", self.show_help))
        help_menu.addAction(self._action("&About", None, self.show_about))
        # Keep Return working from the tree even when the menu has no focus.
        QShortcut(QtGui.QKeySequence("Enter"), self.view, activated=self.connect_selected)

    # ----- tree -----

    def reload_tree(self) -> None:
        self.model.reload(self.tree.build(), self.states_with_connections())
        self.view.apply_expansion()

    def states_with_connections(self) -> Dict[str, str]:
        merged = dict(self.states)
        for device_id in self.browser.connected_ids():
            merged[device_id] = "connected"
        return merged

    def selected_device(self) -> Optional[Device]:
        node = self.view.current_node()
        if node is None or node["kind"] != DEVICE:
            return None
        try:
            return self.store.get_device(node["id"])
        except NotFoundError:
            return None

    def _warn(self, message: str) -> None:
        QtWidgets.QMessageBox.warning(self, "IoT Console", message)

    def _on_clicked(self, _index: Any) -> None:
        device = self.selected_device()
        if device is not None and self.browser.is_connected(device.id):
            self.browser.show_device(device.id)

    def _on_double_click(self, _index: Any) -> None:
        self.connect_selected()

    def _on_dropped(self, kind: str, node_id: str, group_id: Optional[str]) -> None:
        try:
            if kind == GROUP:
                self.tree.move_group(node_id, group_id)
            else:
                self.tree.move_device(node_id, group_id)
        except (ValueError, NotFoundError) as exc:
            self._warn(str(exc))
        QtCore.QTimer.singleShot(0, self.reload_tree)

    # ----- actions -----

    def connect_selected(self) -> None:
        device = self.selected_device()
        if device is None:
            return
        self.browser.connect_device(device, self.vault.resolve(device))

    def disconnect_selected(self) -> None:
        device = self.selected_device()
        if device is not None:
            self.browser.disconnect_device(device.id)

    def open_external(self) -> None:
        device = self.selected_device()
        if device is not None:
            webbrowser.open(device.start_url)

    def refresh_selected(self) -> None:
        device = self.selected_device()
        if device is not None:
            self.checker.check(device)

    def refresh_all_status(self) -> None:
        for device in self.store.list_devices():
            self.checker.check(device)

    def detect_selected(self) -> None:
        device = self.selected_device()
        if device is not None:
            self._detect([device])

    def detect_generic(self) -> None:
        self._detect([device for device in self.store.list_devices() if device.type == DeviceType.GENERIC])

    def _detect(self, devices: List[Device]) -> None:
        if self._detect_count:
            self.statusBar().showMessage("Still detecting device types ...", 5000)
            return
        if not devices:
            self.statusBar().showMessage("There are no Generic devices", 5000)
            return
        jobs = [(device, self.vault.resolve(device)) for device in devices]
        self._detect_count = len(jobs)
        self.statusBar().showMessage("Detecting {} device type(s) ...".format(len(jobs)))
        self._detect_task.start(lambda: detect_all(jobs, 5.0))

    def _on_detected(self, found: Optional[Dict[str, Identity]], _error: str) -> None:
        total = self._detect_count
        self._detect_count = 0
        identified = found or {}
        for device_id, identity in identified.items():
            try:
                device = self.store.get_device(device_id)
            except NotFoundError:
                continue
            device.type = identity.type
            better_name = identity.name or identity.hostname
            if device.name == device.host and better_name:
                device.name = better_name
            self.tree.update_device(device)
        self.reload_tree()
        self.statusBar().showMessage("Identified {} of {} device(s)".format(len(identified), total), 30_000)

    def edit_selected(self) -> None:
        device = self.selected_device()
        if device is not None:
            self.edit_device(device)

    def edit_device(self, device: Optional[Device], default_group: Optional[str] = None) -> None:
        can_store = isinstance(self.vault, PassphraseVault) and self.vault.unlocked
        credentials = self.vault.get(device.credentials_ref) if device and device.credentials_ref else None
        timeout = min(float(self.settings.network_timeout), 5.0)
        dialog = DeviceDialog(self.tree.build(), device, credentials, default_group, can_store, self, timeout)
        if not exec_dialog(dialog):
            return
        new_device = dialog.result_device()
        try:
            if device is None:
                self.tree.add_device(new_device)
            else:
                self.tree.update_device(new_device)
            self._save_credentials(new_device, dialog.result_credentials())
        except (ValueError, NotFoundError) as exc:
            self._warn(str(exc))
        self.reload_tree()
        self.refresh_all_status()

    def discover_devices(self) -> None:
        known = [device.host for device in self.store.list_devices()]
        self._add_found(DiscoveryDialog(self.tree.build(), known, self))

    def scan_network(self, default_group: Optional[str] = None) -> None:
        known = [device.host for device in self.store.list_devices()]
        self._add_found(ScanDialog(self.tree.build(), known, default_group, self))

    def _add_found(self, dialog: Any) -> None:
        if not exec_dialog(dialog):
            return
        group_id = dialog.selected_group()
        added = 0
        for found in dialog.selected():
            device = Device(name=found.name, host=found.host, type=found.type, port=found.port, group_id=group_id)
            try:
                self.tree.add_device(device)
                added += 1
            except ValueError as exc:
                self._warn("{}: {}".format(found.name, exc))
        if added:
            self.statusBar().showMessage("Added {} device(s)".format(added), 5000)
            self.reload_tree()
            self.refresh_all_status()

    def _save_credentials(self, device: Device, credentials: Any) -> None:
        if not isinstance(self.vault, PassphraseVault) or not self.vault.unlocked:
            return
        if credentials is None:
            if device.credentials_ref:
                self.vault.delete(device.credentials_ref)
                device.credentials_ref = ""
                self.tree.update_device(device)
            return
        device.credentials_ref = device.id
        self.vault.set(device.id, credentials)
        self.tree.update_device(device)

    def add_group(self, parent_id: Optional[str]) -> None:
        name, accepted = QtWidgets.QInputDialog.getText(self, "New group", "Group name (for example Lounge):")
        if accepted and name.strip():
            try:
                self.tree.add_group(name, parent_id)
            except ValueError as exc:
                self._warn(str(exc))
            self.reload_tree()

    def rename_selected(self) -> None:
        node = self.view.current_node()
        if node is None:
            return
        current = self.view.currentIndex().data()
        text = str(current).split("   ")[0]
        name, accepted = QtWidgets.QInputDialog.getText(
            self, "Rename", "New name:", qenum(QtWidgets.QLineEdit, "EchoMode", "Normal"), text
        )
        if not accepted or not name.strip():
            return
        try:
            if node["kind"] == GROUP:
                self.tree.rename_group(node["id"], name)
            else:
                self.tree.rename_device(node["id"], name)
        except ValueError as exc:
            self._warn(str(exc))
        self.reload_tree()

    def delete_selected(self) -> None:
        node = self.view.current_node()
        if node is None:
            return
        if node["kind"] == GROUP:
            count = self.tree.count_below(node["id"])
            question = "Delete this group and the {} device(s) in it? This cannot be undone.".format(count)
        else:
            question = "Delete this device? This cannot be undone."
        yes = qenum(QtWidgets.QMessageBox, "StandardButton", "Yes")
        no = qenum(QtWidgets.QMessageBox, "StandardButton", "No")
        if QtWidgets.QMessageBox.question(self, "Delete", question, yes | no, no) != yes:
            return
        if node["kind"] == GROUP:
            doomed = [d.id for d in self.store.list_devices() if self._in_group(d, node["id"])]
            self.tree.delete_group(node["id"])
        else:
            doomed = [node["id"]]
            self.tree.delete_device(node["id"])
        for device_id in doomed:
            self.browser.disconnect_device(device_id)
        self.reload_tree()

    def _in_group(self, device: Device, group_id: str) -> bool:
        if device.group_id is None:
            return False
        return self.store.is_descendant(device.group_id, group_id)

    # ----- context menu -----

    def _on_context_menu(self, point: Any) -> None:
        index = self.view.indexAt(point)
        if index.isValid():
            self.view.setCurrentIndex(index)
        node = self.view.current_node() if index.isValid() else None
        menu = QtWidgets.QMenu(self)
        if node is None:
            menu.addAction(self._action("Add group...", None, lambda: self.add_group(None)))
            menu.addAction(self._action("Add device...", None, lambda: self.edit_device(None)))
            menu.addAction(self._action("Discover devices...", None, self.discover_devices))
            menu.addAction(self._action("Scan network...", None, lambda: self.scan_network(None)))
        elif node["kind"] == DEVICE:
            menu.addAction(self._action("Connect", None, self.connect_selected))
            menu.addAction(self._action("Disconnect", None, self.disconnect_selected))
            menu.addAction(self._action("Open in external browser", None, self.open_external))
            menu.addSeparator()
            menu.addAction(self._action("Edit...", None, self.edit_selected))
            menu.addAction(self._action("Delete", None, self.delete_selected))
            menu.addSeparator()
            menu.addAction(self._action("Refresh status", None, self.refresh_selected))
            menu.addAction(self._action("Detect type", None, self.detect_selected))
            menu.addAction(self._action("Scan network...", None, lambda: self.scan_network(None)))
        else:
            group_id = node["id"]
            menu.addAction(self._action("Add device here...", None, lambda: self.edit_device(None, group_id)))
            menu.addAction(self._action("Add subgroup...", None, lambda: self.add_group(group_id)))
            menu.addAction(self._action("Scan network...", None, lambda: self.scan_network(group_id)))
            menu.addSeparator()
            menu.addAction(self._action("Rename...", None, self.rename_selected))
            menu.addAction(self._action("Delete", None, self.delete_selected))
        exec_menu(menu, self.view.viewport().mapToGlobal(point))

    # ----- status -----

    def _on_checked(self, device_id: str, result: ReachResult) -> None:
        self.states[device_id] = "online" if result.ok else "offline"
        try:
            device = self.store.get_device(device_id)
        except NotFoundError:
            return
        stamp = time.strftime("%H:%M:%S", time.localtime(result.checked_at))
        detail = "{:.0f} ms".format(result.latency_ms or 0) if result.ok else result.error
        self.check_label.setText(
            "Last check {}: {} {} ({})".format(stamp, device.name, "online" if result.ok else "offline", detail)
        )
        self.reload_tree()

    def _on_connection_changed(self, device_id: str, connected: bool) -> None:
        try:
            device = self.store.get_device(device_id)
            name = device.name
        except NotFoundError:
            name = device_id
        if connected:
            self.connection_label.setText("Connected: {}".format(name))
        else:
            others = self.browser.connected_ids()
            self.connection_label.setText("Connected: {} device(s)".format(len(others)) if others else "Not connected")
        self.reload_tree()

    # ----- settings / help -----

    def show_settings(self) -> None:
        can_store = isinstance(self.vault, PassphraseVault) and self.vault.unlocked
        dialog = SettingsDialog(self.settings, self.vault.default(), can_store, self)
        if not exec_dialog(dialog):
            return
        self.settings = dialog.result_settings()
        self.settings_file.save(self.settings)
        if isinstance(self.vault, PassphraseVault) and self.vault.unlocked:
            self.vault.set_default(dialog.result_default_credentials())

    def show_help(self) -> None:
        dialog = HelpDialog(self)
        exec_dialog(dialog)

    def show_about(self) -> None:
        QtWidgets.QMessageBox.about(
            self,
            "About",
            "IoT Console {}\nManage WLED, Tasmota, ESPHome and Shelly devices through their own web UIs.".format(
                __version__
            ),
        )

    # ----- shutdown -----

    def closeEvent(self, event: Any) -> None:  # noqa: N802 (Qt override)
        self.timer.stop()
        self.browser.disconnect_all()
        self.checker.shutdown()
        self.store.close()
        event.accept()
