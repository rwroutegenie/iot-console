"""Embedded browser: one isolated QtWebEngine profile per connected device."""

from __future__ import annotations

import itertools
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, cast

from ..core.models import Device
from ..core.vault import Credentials
from .qt_compat import (
    IS_QT6,
    Qt,
    QtCore,
    QtWidgets,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineView,
    Signal,
    qenum,
)

_counter = itertools.count(1)
log = logging.getLogger("iot_console.browser")
ERR_ABORTED = -3  # Chromium: the load was replaced by another one, not a failure


class DevicePage(QWebEnginePage):
    """Page that answers HTTP auth from the vault and accepts the device's own certificate."""

    def __init__(self, profile: Any, device: Device, credentials: Optional[Credentials], parent: Any) -> None:
        super().__init__(profile, parent)
        self._device = device
        self._credentials = credentials
        self._auth_tried = False
        self.authenticationRequired.connect(self._on_auth)
        if IS_QT6:
            cast(Any, self).certificateError.connect(self._on_cert_error)

    def _on_auth(self, url: Any, authenticator: Any) -> None:
        if self._credentials is not None and not self._auth_tried:
            self._auth_tried = True
            authenticator.setUser(self._credentials.username)
            authenticator.setPassword(self._credentials.password)
            return
        user, accepted = QtWidgets.QInputDialog.getText(None, "Sign in", "User name for " + self._device.name)
        if not accepted:
            return
        password, accepted = QtWidgets.QInputDialog.getText(
            None, "Sign in", "Password", qenum(QtWidgets.QLineEdit, "EchoMode", "Password")
        )
        if accepted:
            authenticator.setUser(user)
            authenticator.setPassword(password)

    def _on_cert_error(self, error: Any) -> None:
        # Qt6: devices on a LAN commonly use self-signed certificates.
        error.acceptCertificate()

    if not IS_QT6:

        def certificateError(self, error: Any) -> bool:  # noqa: N802 (Qt5 virtual)
            return True


class _Session:
    def __init__(self, device: Device, view: Any, page: Any, profile: Any) -> None:
        self.device = device
        self.view = view
        self.page = page
        self.profile = profile


class BrowserPane(QtWidgets.QWidget):
    connection_changed = Signal(str, bool)
    status_message = Signal(str)

    def __init__(self, storage_dir: Path, parent: Any = None) -> None:
        super().__init__(parent)
        self._storage = storage_dir
        self._sessions: Dict[str, _Session] = {}
        self._current: Optional[str] = None

        self.back_button = QtWidgets.QToolButton()
        self.back_button.setText("\u25C0")
        self.back_button.setToolTip("Back (Alt+Left)")
        self.forward_button = QtWidgets.QToolButton()
        self.forward_button.setText("\u25B6")
        self.forward_button.setToolTip("Forward (Alt+Right)")
        self.reload_button = QtWidgets.QToolButton()
        self.reload_button.setText("\u21BB")
        self.reload_button.setToolTip("Reload (F5)")
        self.address = QtWidgets.QLineEdit()
        self.address.setPlaceholderText("Select a device and double-click to connect")

        bar = QtWidgets.QHBoxLayout()
        bar.setContentsMargins(4, 4, 4, 4)
        for widget in (self.back_button, self.forward_button, self.reload_button, self.address):
            bar.addWidget(widget)

        self.stack = QtWidgets.QStackedWidget()
        self.placeholder = QtWidgets.QLabel("Double-click a device to connect.")
        self.placeholder.setAlignment(qenum(Qt, "AlignmentFlag", "AlignCenter"))
        self.stack.addWidget(self.placeholder)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(bar)
        layout.addWidget(self.stack)

        self.back_button.clicked.connect(self.back)
        self.forward_button.clicked.connect(self.forward)
        self.reload_button.clicked.connect(self.reload)
        self.address.returnPressed.connect(self._navigate_from_address)

    # ----- queries -----

    def is_connected(self, device_id: str) -> bool:
        return device_id in self._sessions

    def connected_ids(self) -> List[str]:
        return list(self._sessions)

    def current_device_id(self) -> Optional[str]:
        return self._current

    def current_url(self) -> str:
        session = self._session()
        if session is None:
            return ""
        return str(session.view.url().toString())

    # ----- connect / disconnect -----

    def connect_device(self, device: Device, credentials: Optional[Credentials]) -> None:
        if device.id in self._sessions:
            self.show_device(device.id)
            return
        profile = QWebEngineProfile("device-{}-{}".format(device.id, next(_counter)), self)
        folder = self._storage / device.id
        folder.mkdir(parents=True, exist_ok=True)
        profile.setPersistentStoragePath(str(folder / "storage"))
        profile.setCachePath(str(folder / "cache"))
        page = DevicePage(profile, device, credentials, self)
        view = QWebEngineView()
        view.setPage(page)
        self.stack.addWidget(view)
        session = _Session(device, view, page, profile)
        self._sessions[device.id] = session
        view.urlChanged.connect(lambda url, did=device.id: self._on_url(did, url))
        if IS_QT6:
            page.loadingChanged.connect(lambda info, did=device.id: self._on_loading(did, info))
        else:
            view.loadFinished.connect(lambda ok, did=device.id: self._on_loaded(did, ok))
        view.load(QtCore.QUrl(device.start_url))
        self.show_device(device.id)
        self.address.setText(device.start_url)
        self.connection_changed.emit(device.id, True)

    def disconnect_device(self, device_id: str) -> None:
        session = self._sessions.pop(device_id, None)
        if session is None:
            return
        self.stack.removeWidget(session.view)
        session.view.deleteLater()
        session.page.deleteLater()
        session.profile.deleteLater()
        if self._current == device_id:
            self._current = None
            self.stack.setCurrentWidget(self.placeholder)
            self.address.clear()
        self.connection_changed.emit(device_id, False)

    def disconnect_all(self) -> None:
        for device_id in list(self._sessions):
            self.disconnect_device(device_id)

    def show_device(self, device_id: str) -> None:
        session = self._sessions.get(device_id)
        if session is None:
            return
        self._current = device_id
        self.stack.setCurrentWidget(session.view)
        self.address.setText(session.view.url().toString())

    # ----- navigation -----

    def _session(self) -> Optional[_Session]:
        if self._current is None:
            return None
        return self._sessions.get(self._current)

    def back(self) -> None:
        session = self._session()
        if session is not None:
            session.view.back()

    def forward(self) -> None:
        session = self._session()
        if session is not None:
            session.view.forward()

    def reload(self) -> None:
        session = self._session()
        if session is not None:
            session.view.reload()

    def focus_address(self) -> None:
        self.address.setFocus()
        self.address.selectAll()

    def _navigate_from_address(self) -> None:
        session = self._session()
        if session is None:
            return
        text = self.address.text().strip()
        if not text:
            return
        if "://" not in text:
            if not text.startswith("/"):
                text = "/" + text
            text = session.device.base_url + text
        session.view.load(QtCore.QUrl(text))

    def _on_url(self, device_id: str, url: Any) -> None:
        if device_id == self._current:
            self.address.setText(url.toString())

    def _on_loading(self, device_id: str, info: Any) -> None:
        # Qt6 says why a page failed; Qt5 only says that it did.
        if info.status() != info.LoadStatus.LoadFailedStatus or info.errorCode() == ERR_ABORTED:
            return
        reason = info.errorString() or "error {}".format(info.errorCode())
        self._report_failure(device_id, reason, info.url().toString())

    def _on_loaded(self, device_id: str, ok: bool) -> None:
        if not ok:
            self._report_failure(device_id, "", "")

    def _report_failure(self, device_id: str, reason: str, url: str) -> None:
        session = self._sessions.get(device_id)
        if session is None:
            return
        message = "{}: page failed to load".format(session.device.name)
        if reason:
            message += " ({})".format(reason)
        log.warning("%s %s", message, url)
        self.status_message.emit(message)
