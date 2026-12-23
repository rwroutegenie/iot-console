# Troubleshooting

## Device not loading

* Check the state dot. Red means the host and port cannot be reached from this computer. Check the IP address, VLANs and firewalls. (A blocked firewall rule is the most common cause.)
* Check the scheme and port. A device on `https` needs scheme `https`. Self-signed certificates are accepted for the device's own page.
* Use a fixed IP or a reserved DHCP lease. mDNS names such as `device.local` do not resolve on every network.
* If a page loads in an ordinary browser but not here, try **Open in external browser** and tell us which device and firmware it was.

## Login issues

* Add credentials in the device dialog, or set default credentials in Settings.
* Devices with a login form keep their session in a cookie. Disconnect and connect again to start a fresh session.
* If the vault is locked (you chose **Continue without vault**), saved credentials are not used and the browser asks instead.

## Discovery

File > Discover devices scans with mDNS (`_wled`, `_esphomelib`, `_shelly` and `_http` services whose name starts with wled, tasmota, esphome or shelly). mDNS does not cross subnets or VLANs, and firewalls often block UDP 5353. If nothing is found, add the device by hand and use **Resolve hostname**.

## Logs

The log file is shown in Settings. By default it is `logs/iot-console.log` in the data folder (`%APPDATA%\IoTConsole` on Windows). Set the log level to `debug` for more detail.

The app used to be called Device Web Console. On first start it moves the old `DeviceConsole` data folder to the new name. Close the old app first. If the folder cannot be moved, the app keeps using the old one and tries again next time.

## Scan network

Right-click the tree and choose **Scan network...** (or File > Scan network, Ctrl+Shift+S). Enter a subnet such as `192.168.1.0/24` (up to 1024 hosts). Every address is checked on port 80, then WLED, Tasmota, Shelly and ESPHome devices are identified by their API. Other web servers appear as Generic. A scan can take up to a minute on a /24, and closing the dialog stops it.
