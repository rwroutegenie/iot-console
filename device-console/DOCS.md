# Device Web Console

This document is generated from the help pages shipped with the app. Do not edit it by hand: edit `device_console/help/*.md` and run `python tools/build_docs.py`.

# Installing the add-on

Device Web Console installs from a GitHub repository added to Home Assistant as a custom add-on repository.

1. In Home Assistant open **Settings → Add-ons → Add-on Store**.
2. Click the **⋮** menu (top right) and choose **Repositories**.
3. Paste the repository URL (for example `https://github.com/rwroutegenie/device-console`) and click **Add**, then **Close**.
4. Reload the store page. **Device Web Console** appears under the new repository.
5. Open it, click **Install**, then **Start**. Enable **Start on boot**.
6. Enable **Show in sidebar**. The console opens inside Home Assistant through ingress.

The add-on runs as a supervised service. The container has a Docker health check on its `/health` endpoint, and s6 restarts the service if it exits. (Home Assistant's own `watchdog` option is obsolete, so it is not used.) Supported architectures are amd64 and aarch64; Home Assistant dropped armv7 in 2025.12.

## Add-on options

| Option | Meaning |
| --- | --- |
| `log_level` | `debug`, `info`, `warning` or `error`. |
| `log_file` | Optional file path for JSON log lines with rotation. Empty means the add-on log only. |
| `proxy_timeout` | Seconds to wait for a device before the proxy gives up (5 to 300). |
| `default_username` / `default_password` | Credentials for devices that have no entry of their own. |
| `device_credentials` | List of `name`, `username`, `password`. A device uses the entry whose name equals its **credentials reference**. |
| `discovery` | Reserved for mDNS discovery. Not implemented in version 0.1. |

Passwords live in the add-on options managed by Home Assistant. They are never written to the device database.

# Devices, groups and the tree

The left pane is a tree. Top-level nodes are groups or locations such as Lounge, Garage or Office. Devices sit under groups. Groups can contain subgroups. A device shows its type icon, name, host and port, and a state dot.

| State dot | Meaning |
| --- | --- |
| Grey | Not checked yet. |
| Green | The device accepted a TCP connection on its port. |
| Red | The check failed. |
| Blue | Connected in the right pane. |

## Device fields

Name, type (WLED, Tasmota, ESPHome, Shelly or Generic), host, port, scheme (`http` or `https`), optional path, optional group, notes, and a credentials reference.

## Managing the tree

* **Add** a group or device from the toolbar, the File menu or the right-click menu.
* **Rename** with F2 (desktop) or the context menu.
* **Move** by dragging a device or group onto a group. Dropping on a device moves it next to that device. Dropping on empty space moves it to the top level.
* **Delete** with the Delete key or the context menu. Deleting a group also deletes its subgroups and devices, after a confirmation.

The tree is stored in a local SQLite database. In the add-on it lives in the add-on data folder, so it survives updates and is included in add-on backups.

# Connecting and disconnecting

* **Single-click** selects a device.
* **Double-click** connects. The device's own web UI opens in the right pane.
* **Right-click** offers Connect, Disconnect, Open in external browser, Edit, Delete and Refresh status.

The right pane behaves like a browser: back, forward, reload and an address bar. Type a path such as `/settings` or a full URL. In the add-on the address bar shows the path on the device, not the proxy path.

On the desktop each connected device has its own browser profile, so cookies and logins never leak between devices. Several devices can stay connected at the same time. Disconnect discards the session.

The status bar shows the connection state and the result and time of the last reachability check. Checks run every minute and when you choose **Refresh status**.

If a page does not render in the add-on, use **Open in new tab**. See *The proxy and its limits*.

# Credentials

Many devices protect their web UI with HTTP basic authentication. The console can answer that prompt for you.

## Desktop

Credentials are encrypted at rest. On first start you choose a **vault passphrase**. A key is derived from it with PBKDF2-HMAC-SHA256 (600,000 iterations) and every entry is encrypted with Fernet (AES-128-CBC with HMAC). Only the encrypted vault file is written to disk. If you forget the passphrase the stored passwords cannot be recovered; delete `vault.json` and enter them again.

Choosing **Continue without vault** disables stored credentials. The browser then asks for a user name and password when a device requires one.

Set per-device credentials in the device dialog. **Settings** holds default credentials for devices without their own.

## Add-on

Credentials come from the add-on options (`default_username`, `default_password`, `device_credentials`). Set a device's **credentials reference** to the `name` of an entry. The proxy adds the `Authorization` header itself, so the browser never sees the password.

## Limits

Only HTTP basic authentication is supported. Devices that use a login form keep their own session cookie in the browser.

# The proxy and its limits

Home Assistant is normally served over HTTPS, while most devices speak plain HTTP on the LAN. Browsers block that mixed content inside an HTTPS page. So, in add-on mode, every device is proxied through the add-on under `/device/<id>/` (behind the ingress prefix).

## What the proxy does

* Forwards requests and streams large or long-lived responses.
* Forwards WebSocket upgrades (WLED and ESPHome use them for live state).
* Rewrites root-relative URLs in HTML and CSS, quoted paths in JavaScript, redirects and cookie paths.
* Injects a small script that fixes `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource` and `history` URLs created at runtime.
* Removes `X-Frame-Options` and the `frame-ancestors` part of `Content-Security-Policy`, and removes `integrity` attributes that rewriting would break.
* Adds HTTP basic credentials when configured.
* Does not verify certificates of `https` devices, because LAN devices use self-signed certificates.

## Limits

* Rewriting is best effort. A page that builds URLs in unusual ways, for example from a hard-coded absolute address or a Service Worker, may not work.
* Only devices already in your tree can be reached through the proxy.
* Cookies are not shared between devices or with Home Assistant.
* WebSocket and streaming pages stop when the add-on stops.
* Compressed responses are requested uncompressed so they can be rewritten, which uses a little more bandwidth.
* Firmware uploads up to 64 MiB are accepted.
* Only tested end to end with WLED in version 0.1. Tasmota, ESPHome and Shelly use the same proxy but have had less testing.

## Fallback

If a device still fails to render, choose **Open in new tab** in the toolbar. That opens the proxied page in its own tab. If that fails too, open the device directly at its own address.

## Desktop mode

The desktop app loads devices directly. There is no mixed-content problem and no proxy.

# Troubleshooting

## Device not loading

* Check the state dot. Red means the host and port cannot be reached from where the console runs. For the add-on that is the Home Assistant host, so check VLANs and firewalls.
* Check the scheme and port. A device on `https` needs scheme `https`.
* Use a fixed IP or a reserved DHCP lease. mDNS names such as `device.local` often do not resolve inside the add-on container.
* A 504 page means the device did not answer within `proxy_timeout`. Increase the timeout for slow devices.

## Mixed content

A blank frame and a console message about "mixed content" mean the page was loaded directly over HTTP inside HTTPS. In the add-on always connect from the tree, which uses the proxy. Do not paste `http://` device addresses into the address bar. Use paths such as `/settings`.

## Login issues

* Add credentials, or set a **credentials reference** that matches an add-on option entry name.
* Devices with a login form keep their session in a cookie. Clear it by disconnecting and connecting again (desktop) or reloading.
* On the desktop, if the vault is locked, saved credentials are not used.

## Page renders but live data is missing

WebSocket traffic may be blocked by a reverse proxy in front of Home Assistant. Make sure it forwards WebSocket upgrades.

## Discovery

Automatic discovery (mDNS `_http._tcp` and `_esphomelib._tcp`) is planned but not in version 0.1. Add devices by hand.

## Logs

Add-on: open the add-on **Log** tab and set `log_level` to `debug`. Desktop: see the log file shown in Settings, by default `logs/device-console.log` in the data folder.

# Keyboard shortcuts

## Desktop

| Shortcut | Action |
| --- | --- |
| Enter / double-click | Connect to the selected device |
| Ctrl+D | Disconnect |
| Ctrl+E | Open in external browser |
| Ctrl+R | Refresh status |
| Ctrl+N | New device |
| Ctrl+Shift+N | New group |
| F2 | Rename |
| F4 | Edit |
| Delete | Delete |
| Alt+Left / Alt+Right | Back / Forward |
| F5 | Reload |
| Ctrl+L | Focus the address bar |
| Ctrl+, | Settings |
| F1 | Help |
| Ctrl+Q | Quit |

## Add-on

| Shortcut | Action |
| --- | --- |
| Double-click | Connect |
| Right-click | Context menu |
| Alt+Left / Alt+Right | Back / Forward |
| F5 | Reload the device page |
| Delete | Delete the selected item |
| Esc | Close the context menu |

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

# Windows versions and the legacy build

| Windows version | Build to use |
| --- | --- |
| Windows 10 1809 or newer, Windows 11, Server 2019 or newer | Default build (PyQt6) |
| Windows Server 2012, Server 2012 R2, Windows 8.1 | **Legacy build (PyQt5)**, file name contains `LEGACY-win2012-pyqt5` |

PyQt6 needs Qt 6, which requires Windows 10 or newer. Qt 5.15 (PyQt5) still supports older Windows, so the legacy build uses it.

The legacy build is made with Python 3.8, the last Python release that officially supports the oldest of these systems; Python 3.9 and later require Windows 8.1 or newer (Server 2012 R2). Pins are in `requirements-legacy.txt`. The legacy build uses an older Chromium inside Qt WebEngine (Chromium 83), so some modern device pages may look or behave differently.

macOS and Linux have only the PyQt6 build.

The same source runs under both Qt versions through `device_console.desktop.qt_compat`, which tries PyQt6 first and falls back to PyQt5.
