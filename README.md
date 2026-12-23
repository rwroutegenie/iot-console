# Device Web Console

One codebase, two ways to run it. It manages WLED, Tasmota, ESPHome and Shelly devices through their own web UIs, with a group/device tree on the left and the device page on the right.

* **Home Assistant add-on** (`device-console/`): sidebar panel through ingress, with a reverse proxy so HTTP devices work inside HTTPS Home Assistant.
* **Desktop app** (Windows, macOS, Linux): PyQt6 with QtWebEngine, one isolated browser profile per device. A PyQt5 build exists for Windows Server 2012 / 2012 R2.

## Layout

| Path | Purpose |
| --- | --- |
| `repository.yaml` | Makes this repo addable as a Home Assistant add-on repository |
| `device-console/` | The add-on (config, Dockerfile, s6 service, docs) and the Python package |
| `device-console/app/device_console/core/` | Shared core, no Qt or aiohttp imports |
| `device-console/app/device_console/addon/` | aiohttp server, JSON API, proxy, ingress UI |
| `device-console/app/device_console/desktop/` | PyQt frontend; only `qt_compat.py` imports PyQt |
| `device-console/app/device_console/help/` | Help Markdown, the single source for the in-app help and `DOCS.md` |
| `tests/`, `tools/`, `packaging/`, `.github/workflows/` | Tests, helper scripts, PyInstaller build, CI |

The package lives inside the add-on folder because the Supervisor builds the image from that folder only.

## Develop

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pytest
ruff check .
mypy
```

Run the desktop app from source:

```powershell
python run_desktop.py
```

Run the add-on server locally (no Home Assistant needed):

```powershell
$env:PYTHONPATH = "device-console/app"
python -m device_console.addon --port 8099 --data-dir ./data
```

After editing anything in `help/`, regenerate the add-on docs: `python tools/build_docs.py` (CI fails if `DOCS.md` is stale).

## Adding it to Home Assistant

In Home Assistant: Settings, Add-ons, Add-on Store, the three-dot menu, Repositories, then add `https://github.com/rwroutegenie/device-console`. To ship a change, bump `version` in `device-console/config.yaml` and `device_console/__init__.py` together (a test checks they match), push, then use Check for updates in the add-on store.

## Notes

* Check the base image tags in `device-console/build.yaml` against the current Home Assistant base images; the CI add-on build for all three architectures will tell you.

## Windows Server 2012 / 2012 R2

The legacy build uses Python 3.8 and PyQt5 5.15 (`requirements-legacy.txt`). Python 3.9 and newer require Windows 8.1 / Server 2012 R2 at the very least, and PyQt6 needs Windows 10. The core package is written to run on 3.8 and CI runs its tests on 3.8. The release asset is named `DeviceConsole-LEGACY-win2012-pyqt5-x64.zip`. Confirm it on a real Server 2012 machine before relying on it.

## Not in milestone 1

mDNS discovery (option reserved), Tasmota/ESPHome/Shelly proxy testing beyond the shared proxy code, and code signing (documented as manual steps in the help file).
