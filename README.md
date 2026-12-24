# IoT Console

A desktop app (Windows, macOS, Linux) that manages WLED, Tasmota, ESPHome and Shelly devices through their own web UIs. A tree of groups and devices sits on the left; the selected device's web page is embedded on the right. PyQt6 with QtWebEngine, one isolated browser profile per device. A PyQt5 build exists for Windows Server 2012 / 2012 R2.

## Run from source

```powershell
pip install -r requirements-desktop.txt
python run_desktop.py
```

Double-click a device to connect. Right-click for Connect, Disconnect, Open in external browser, Edit, Delete and Refresh status. Help (F1) has the full guide, built from `src/iot_console/help/*.md`.

## Layout

| Path | Purpose |
| --- | --- |
| `src/iot_console/core/` | Device store (SQLite), tree model, credential vault, reachability checks. No Qt imports |
| `src/iot_console/desktop/` | PyQt frontend. Only `qt_compat.py` imports PyQt; it tries PyQt6 first and falls back to PyQt5 |
| `src/iot_console/help/` | Help pages in Markdown |
| `tests/`, `packaging/`, `.github/workflows/` | Tests, PyInstaller build script, CI |

## Develop

```powershell
pip install -r requirements-dev.txt
pytest
ruff check .
mypy
```

## Builds

On Windows, double-click `build_windows.bat` (or run `.\build_windows.ps1`). It needs 64-bit Python and [Inno Setup](https://jrsoftware.org/isdl.php) 6.3 or newer, and writes to `compiled/`:

* `compiled/IoTConsole/IoTConsole.exe`: the app. Keep the folder together.
* `compiled/IoTConsole-Setup-<version>.exe`: the installer.

Add `-Clean` to start from scratch or `-SkipInstaller` to build only the app. On a Mac, use `build_mac.command`.

`desktop-build.yml` builds Windows (PyQt6), Windows legacy (PyQt5, Python 3.8, named `IoTConsole-LEGACY-win2012-pyqt5-x64`), macOS and Linux. Run it from the Actions tab or push a `v*` tag to attach the builds to a release. Signing and notarisation are manual steps, described in the help.

## Windows Server 2012 / 2012 R2

The legacy build uses Python 3.8 and PyQt5 5.15 (`requirements-legacy.txt`). Python 3.9 and newer need Windows 8.1 / Server 2012 R2 at minimum, and PyQt6 needs Windows 10. The core package is written to run on 3.8 and CI runs its tests there. Confirm the legacy build on a real Server 2012 machine before relying on it.

## Not yet done

Tasmota, ESPHome and Shelly testing on real devices (only WLED has been tried), including the new mDNS discovery and Resolve hostname.
