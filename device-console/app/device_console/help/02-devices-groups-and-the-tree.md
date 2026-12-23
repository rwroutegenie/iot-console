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
