# Building the desktop app

Requirements: Python 3.12 or newer for the default build.

```
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements-desktop.txt
python -m device_console.desktop  # run from source (set PYTHONPATH=device-console/app)
python packaging/build_desktop.py --name DeviceConsole
```

The build script wraps PyInstaller and writes to `dist/`. The GitHub Actions workflow `desktop-build.yml` builds Windows (PyQt6), Windows legacy (PyQt5), macOS and Linux and attaches them to a release.

## Signing (manual)

Signing is not automated.

* **Windows:** sign `DeviceConsole.exe` with `signtool sign /fd SHA256 /tr <timestamp-url> /td SHA256 /a DeviceConsole.exe` using your code-signing certificate.
* **macOS:** sign with `codesign --deep --options runtime --sign "Developer ID Application: NAME" DeviceConsole.app`, notarise with `xcrun notarytool submit DeviceConsole.zip --wait`, then `xcrun stapler staple DeviceConsole.app`.

Unsigned builds work but trigger SmartScreen on Windows and Gatekeeper on macOS.
