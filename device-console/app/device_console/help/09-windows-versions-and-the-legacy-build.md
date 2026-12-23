# Windows versions and the legacy build

| Windows version | Build to use |
| --- | --- |
| Windows 10 1809 or newer, Windows 11, Server 2019 or newer | Default build (PyQt6) |
| Windows Server 2012, Server 2012 R2, Windows 8.1 | **Legacy build (PyQt5)**, file name contains `LEGACY-win2012-pyqt5` |

PyQt6 needs Qt 6, which requires Windows 10 or newer. Qt 5.15 (PyQt5) still supports older Windows, so the legacy build uses it.

The legacy build is made with Python 3.8, the last Python release that officially supports the oldest of these systems; Python 3.9 and later require Windows 8.1 or newer (Server 2012 R2). Pins are in `requirements-legacy.txt`. The legacy build uses an older Chromium inside Qt WebEngine (Chromium 83), so some modern device pages may look or behave differently.

macOS and Linux have only the PyQt6 build.

The same source runs under both Qt versions through `device_console.desktop.qt_compat`, which tries PyQt6 first and falls back to PyQt5.
