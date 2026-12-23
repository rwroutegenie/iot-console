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

Type an IP address and click **Resolve hostname**. The app asks the device (WLED, Tasmota, Shelly or ESPHome) for its hostname, type and name, and fills in the type and, if empty, the name. If the device does not answer its API, it falls back to a reverse DNS lookup.

## Managing the tree

* **Add** a group or device from the toolbar, the File menu or the right-click menu.
* **Discover** devices with File > Discover devices (Ctrl+Shift+D). It scans with mDNS for a few seconds, then adds the ones you tick.
* **Expand or collapse** a group with the arrow beside it or by double-clicking it.
* **Rename** with F2 or the context menu.
* **Move** by dragging a device or group onto a group. Dropping on a device moves it next to that device. Dropping on empty space moves it to the top level.
* **Delete** with the Delete key or the context menu. Deleting a group also deletes its subgroups and devices, after a confirmation.

The tree is stored in a local SQLite database (`devices.db`) in the app's data folder.
