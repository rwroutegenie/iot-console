"""The only module that imports PyQt. All UI code imports Qt from here.

PyQt6 is preferred. PyQt5 (Qt 5.15) is used only when PyQt6 or its WebEngine
cannot be imported, for example on Windows Server 2012 / 2012 R2.

Set IOT_CONSOLE_QT_API=pyqt5 or pyqt6 to force one of them (used by tests).
"""

from __future__ import annotations

import os
from typing import Any

_FORCED = os.environ.get("IOT_CONSOLE_QT_API", "").strip().lower()

QT_API: str
QtCore: Any
QtGui: Any
QtNetwork: Any
QtWidgets: Any
QAction: Any
QShortcut: Any
QWebEnginePage: Any
QWebEngineProfile: Any
QWebEngineView: Any


def _load_pyqt6() -> None:
    global QT_API, QtCore, QtGui, QtNetwork, QtWidgets, QAction, QShortcut
    global QWebEnginePage, QWebEngineProfile, QWebEngineView
    from PyQt6 import QtCore as core
    from PyQt6 import QtGui as gui
    from PyQt6 import QtNetwork as network
    from PyQt6 import QtWidgets as widgets
    from PyQt6.QtWebEngineCore import QWebEnginePage as page
    from PyQt6.QtWebEngineCore import QWebEngineProfile as profile
    from PyQt6.QtWebEngineWidgets import QWebEngineView as view

    QT_API = "PyQt6"
    QtCore, QtGui, QtNetwork, QtWidgets = core, gui, network, widgets
    QAction, QShortcut = gui.QAction, gui.QShortcut
    QWebEnginePage, QWebEngineProfile, QWebEngineView = page, profile, view


def _load_pyqt5() -> None:
    global QT_API, QtCore, QtGui, QtNetwork, QtWidgets, QAction, QShortcut
    global QWebEnginePage, QWebEngineProfile, QWebEngineView
    from PyQt5 import QtCore as core
    from PyQt5 import QtGui as gui
    from PyQt5 import QtNetwork as network
    from PyQt5 import QtWidgets as widgets
    from PyQt5.QtWebEngineWidgets import QWebEnginePage as page
    from PyQt5.QtWebEngineWidgets import QWebEngineProfile as profile
    from PyQt5.QtWebEngineWidgets import QWebEngineView as view

    QT_API = "PyQt5"
    QtCore, QtGui, QtNetwork, QtWidgets = core, gui, network, widgets
    QAction, QShortcut = widgets.QAction, widgets.QShortcut
    QWebEnginePage, QWebEngineProfile, QWebEngineView = page, profile, view


def _select() -> None:
    if _FORCED == "pyqt5":
        _load_pyqt5()
        return
    if _FORCED == "pyqt6":
        _load_pyqt6()
        return
    try:
        _load_pyqt6()
    except ImportError:
        _load_pyqt5()


_select()

IS_QT6 = QT_API == "PyQt6"
Signal = QtCore.pyqtSignal
Slot = QtCore.pyqtSlot
Qt = QtCore.Qt


def qenum(owner: Any, group: str, name: str) -> Any:
    """Resolve an enum member in both the scoped (Qt6) and flat (Qt5) styles."""
    holder = getattr(owner, group, None)
    if holder is not None and hasattr(holder, name):
        return getattr(holder, name)
    return getattr(owner, name)


def exec_dialog(dialog: Any) -> int:
    """Run a modal dialog or menu; PyQt5 names it exec_ on some classes."""
    runner = getattr(dialog, "exec", None) or dialog.exec_
    return int(runner())


def exec_menu(menu: Any, position: Any) -> Any:
    runner = getattr(menu, "exec", None) or menu.exec_
    return runner(position)


def event_pos(event: Any) -> Any:
    """Integer position of a mouse or drag event."""
    if hasattr(event, "position"):
        return event.position().toPoint()
    return event.pos()


def global_pos(event: Any) -> Any:
    if hasattr(event, "globalPosition"):
        return event.globalPosition().toPoint()
    return event.globalPos()


def create_application(argv: Any) -> Any:
    """Create the QApplication. PyQt5 + WebEngine needs shared GL contexts set first."""
    if not IS_QT6:
        QtCore.QCoreApplication.setAttribute(qenum(Qt, "ApplicationAttribute", "AA_ShareOpenGLContexts"))
    app = QtWidgets.QApplication(argv)
    # Devices are on the local network: connect to them directly, not through
    # the system proxy, which usually cannot reach them.
    no_proxy = qenum(QtNetwork.QNetworkProxy, "ProxyType", "NoProxy")
    QtNetwork.QNetworkProxy.setApplicationProxy(QtNetwork.QNetworkProxy(no_proxy))
    return app
