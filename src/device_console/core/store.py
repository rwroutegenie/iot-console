"""SQLite persistence for groups and devices.

Credentials are never stored here. Devices only carry a reference that the
credential vault resolves.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import List, Optional, Union

from .models import Device, Group

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE groups (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    parent_id TEXT REFERENCES groups(id) ON DELETE CASCADE,
    position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE devices (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    host TEXT NOT NULL,
    port INTEGER NOT NULL,
    scheme TEXT NOT NULL,
    path TEXT NOT NULL DEFAULT '',
    group_id TEXT REFERENCES groups(id) ON DELETE CASCADE,
    notes TEXT NOT NULL DEFAULT '',
    credentials_ref TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0
);
"""


class NotFoundError(KeyError):
    """Raised when a device or group id does not exist."""


class DeviceStore:
    def __init__(self, path: Union[str, Path]) -> None:
        self._lock = threading.RLock()
        self._closed = False
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        if str(path) != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        self._migrate()

    def _migrate(self) -> None:
        with self._lock:
            version = self._conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                with self._conn:
                    self._conn.executescript(_SCHEMA)
                    self._conn.execute("PRAGMA user_version={}".format(SCHEMA_VERSION))
            elif version > SCHEMA_VERSION:
                raise RuntimeError("Database was created by a newer version")

    def close(self) -> None:
        """Flush and close the database. Safe to call more than once."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                self._conn.commit()
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                self._conn.close()

    def _next_position(self, table: str, column: str, parent: Optional[str]) -> int:
        sql = "SELECT COALESCE(MAX(position), -1) + 1 FROM {} WHERE {} IS ?".format(table, column)
        return int(self._conn.execute(sql, (parent,)).fetchone()[0])

    # ----- groups -----

    @staticmethod
    def _group(row: sqlite3.Row) -> Group:
        return Group(
            id=row["id"],
            name=row["name"],
            parent_id=row["parent_id"],
            position=row["position"],
        )

    def list_groups(self) -> List[Group]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM groups ORDER BY position, name COLLATE NOCASE").fetchall()
        return [self._group(row) for row in rows]

    def get_group(self, group_id: str) -> Group:
        with self._lock:
            row = self._conn.execute("SELECT * FROM groups WHERE id=?", (group_id,)).fetchone()
        if row is None:
            raise NotFoundError("group " + group_id)
        return self._group(row)

    def add_group(self, group: Group) -> Group:
        group.validate()
        with self._lock, self._conn:
            if group.parent_id is not None:
                self.get_group(group.parent_id)
            group.position = self._next_position("groups", "parent_id", group.parent_id)
            self._conn.execute(
                "INSERT INTO groups (id, name, parent_id, position) VALUES (?,?,?,?)",
                (group.id, group.name, group.parent_id, group.position),
            )
        return group

    def rename_group(self, group_id: str, name: str) -> Group:
        group = self.get_group(group_id)
        group.name = name.strip()
        group.validate()
        with self._lock, self._conn:
            self._conn.execute("UPDATE groups SET name=? WHERE id=?", (group.name, group_id))
        return group

    def is_descendant(self, group_id: str, ancestor_id: str) -> bool:
        """True if group_id equals ancestor_id or lies below it."""
        current: Optional[str] = group_id
        seen = set()
        while current is not None and current not in seen:
            if current == ancestor_id:
                return True
            seen.add(current)
            current = self.get_group(current).parent_id
        return False

    def move_group(self, group_id: str, parent_id: Optional[str]) -> Group:
        group = self.get_group(group_id)
        if parent_id is not None:
            self.get_group(parent_id)
            if self.is_descendant(parent_id, group_id):
                raise ValueError("A group cannot be moved into itself or its own subgroup")
        with self._lock, self._conn:
            position = self._next_position("groups", "parent_id", parent_id)
            self._conn.execute(
                "UPDATE groups SET parent_id=?, position=? WHERE id=?",
                (parent_id, position, group_id),
            )
        group.parent_id = parent_id
        group.position = position
        return group

    def delete_group(self, group_id: str) -> None:
        """Delete a group together with all subgroups and devices below it."""
        self.get_group(group_id)
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM groups WHERE id=?", (group_id,))

    # ----- devices -----

    @staticmethod
    def _device(row: sqlite3.Row) -> Device:
        return Device(
            id=row["id"],
            name=row["name"],
            type=row["type"],
            host=row["host"],
            port=row["port"],
            scheme=row["scheme"],
            path=row["path"],
            group_id=row["group_id"],
            notes=row["notes"],
            credentials_ref=row["credentials_ref"],
            position=row["position"],
        )

    def list_devices(self) -> List[Device]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM devices ORDER BY position, name COLLATE NOCASE").fetchall()
        return [self._device(row) for row in rows]

    def get_device(self, device_id: str) -> Device:
        with self._lock:
            row = self._conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
        if row is None:
            raise NotFoundError("device " + device_id)
        return self._device(row)

    def add_device(self, device: Device) -> Device:
        device.validate()
        with self._lock, self._conn:
            if device.group_id is not None:
                self.get_group(device.group_id)
            device.position = self._next_position("devices", "group_id", device.group_id)
            self._conn.execute(
                "INSERT INTO devices (id, name, type, host, port, scheme, path, group_id,"
                " notes, credentials_ref, position) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    device.id,
                    device.name,
                    device.type.value,
                    device.host,
                    device.port,
                    device.scheme,
                    device.path,
                    device.group_id,
                    device.notes,
                    device.credentials_ref,
                    device.position,
                ),
            )
        return device

    def update_device(self, device: Device) -> Device:
        device.validate()
        current = self.get_device(device.id)
        with self._lock, self._conn:
            if device.group_id is not None:
                self.get_group(device.group_id)
            if device.group_id != current.group_id:
                device.position = self._next_position("devices", "group_id", device.group_id)
            else:
                device.position = current.position
            self._conn.execute(
                "UPDATE devices SET name=?, type=?, host=?, port=?, scheme=?, path=?,"
                " group_id=?, notes=?, credentials_ref=?, position=? WHERE id=?",
                (
                    device.name,
                    device.type.value,
                    device.host,
                    device.port,
                    device.scheme,
                    device.path,
                    device.group_id,
                    device.notes,
                    device.credentials_ref,
                    device.position,
                    device.id,
                ),
            )
        return device

    def move_device(self, device_id: str, group_id: Optional[str]) -> Device:
        device = self.get_device(device_id)
        device.group_id = group_id
        return self.update_device(device)

    def delete_device(self, device_id: str) -> None:
        self.get_device(device_id)
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM devices WHERE id=?", (device_id,))
