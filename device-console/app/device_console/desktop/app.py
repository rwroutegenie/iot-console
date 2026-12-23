"""Desktop entry point."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, List, Optional

from ..core.logging_setup import configure_logging
from ..core.settings import Settings, SettingsFile, default_data_dir
from ..core.store import DeviceStore
from ..core.vault import CredentialVault, NullVault, PassphraseVault, WrongPassphraseError
from .qt_compat import IS_QT6, QT_API, Qt, QtCore, QtGui, QtWidgets, qenum


def apply_theme(app: Any, theme: str) -> None:
    if theme == "system":
        return
    app.setStyle("Fusion")
    palette = QtGui.QPalette()
    if theme == "dark":
        colors = {
            "Window": "#1c2029",
            "WindowText": "#e4e8f1",
            "Base": "#14171f",
            "AlternateBase": "#1c2029",
            "Text": "#e4e8f1",
            "Button": "#262b37",
            "ButtonText": "#e4e8f1",
            "Highlight": "#2f6fed",
            "HighlightedText": "#ffffff",
            "ToolTipBase": "#262b37",
            "ToolTipText": "#e4e8f1",
        }
        for name, value in colors.items():
            palette.setColor(qenum(QtGui.QPalette, "ColorRole", name), QtGui.QColor(value))
        app.setPalette(palette)


def unlock_vault(path: Path) -> CredentialVault:
    from .dialogs import ask_passphrase

    vault = PassphraseVault(path)
    error = ""
    while True:
        passphrase = ask_passphrase(not vault.exists, None, error)
        if passphrase is None:
            return NullVault()
        try:
            vault.unlock(passphrase)
        except WrongPassphraseError:
            error = "That passphrase is wrong."
            continue
        return vault


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Device Web Console")
    parser.add_argument("--data-dir", default="", help="Folder for the database, vault and settings")
    parser.add_argument("--log-level", default="")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    settings_file = SettingsFile(data_dir / "settings.json")
    settings: Settings = settings_file.load()
    level = args.log_level or settings.log_level
    log_file = settings.log_file or str(data_dir / "logs" / "device-console.log")
    configure_logging(level, log_file)
    log = logging.getLogger("device_console.desktop")
    log.info("starting with %s", QT_API)

    if not IS_QT6:
        QtCore.QCoreApplication.setAttribute(qenum(Qt, "ApplicationAttribute", "AA_ShareOpenGLContexts"))
    app = QtWidgets.QApplication(sys.argv[:1])
    app.setApplicationName("Device Web Console")
    apply_theme(app, settings.theme)
    vault = unlock_vault(data_dir / "vault.json")
    store = DeviceStore(data_dir / "devices.db")

    from .main_window import MainWindow

    window = MainWindow(store, vault, settings, settings_file, data_dir)
    window.show()
    runner = getattr(app, "exec", None) or app.exec_
    code = int(runner())
    store.close()
    log.info("exit %d", code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
