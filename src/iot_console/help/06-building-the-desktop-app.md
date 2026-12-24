# Building the desktop app

Requirements: Python 3.12 or newer for the default build.

```
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements-desktop.txt
python run_desktop.py            # run from source
python packaging/build_desktop.py --name IoTConsole
```

On Windows, `build_windows.bat` does all of this in one step. It builds the app and an Inno Setup installer into the `compiled` folder. The installer version comes from `__version__` in `src/iot_console/__init__.py`. On a Mac, use `build_mac.command`.

The build script wraps PyInstaller and writes to `dist/`. The GitHub Actions workflow `desktop-build.yml` builds Windows (PyQt6), Windows legacy (PyQt5), macOS and Linux and attaches them to a release.

## Signing (manual)

Signing is not automated.

* **Windows:** sign `IoTConsole.exe` with `signtool sign /fd SHA256 /tr <timestamp-url> /td SHA256 /a IoTConsole.exe` using your code-signing certificate.
* **macOS:** sign with `codesign --deep --options runtime --sign "Developer ID Application: NAME" IoTConsole.app`, notarise with `xcrun notarytool submit IoTConsole.zip --wait`, then `xcrun stapler staple IoTConsole.app`.

Unsigned builds work but trigger SmartScreen on Windows and Gatekeeper on macOS.
