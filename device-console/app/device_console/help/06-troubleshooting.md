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
