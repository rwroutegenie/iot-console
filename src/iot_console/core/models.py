"""Plain data models for devices and groups."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional

SCHEMES = ("http", "https")
DEFAULT_PORTS = {"http": 80, "https": 443}


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class DeviceType(str, Enum):
    WLED = "wled"
    TASMOTA = "tasmota"
    ESPHOME = "esphome"
    SHELLY = "shelly"
    GENERIC = "generic"

    @property
    def label(self) -> str:
        return TYPE_LABELS[self]


TYPE_LABELS: Dict[DeviceType, str] = {
    DeviceType.WLED: "WLED",
    DeviceType.TASMOTA: "Tasmota",
    DeviceType.ESPHOME: "ESPHome",
    DeviceType.SHELLY: "Shelly",
    DeviceType.GENERIC: "Generic",
}


@dataclass
class Group:
    name: str
    parent_id: Optional[str] = None
    id: str = field(default_factory=new_id)
    position: int = 0

    def __post_init__(self) -> None:
        self.name = self.name.strip()

    def validate(self) -> None:
        if not self.name:
            raise ValueError("Group name must not be empty")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "parent_id": self.parent_id,
            "position": self.position,
        }


@dataclass
class Device:
    name: str
    host: str
    type: DeviceType = DeviceType.GENERIC
    port: int = 80
    scheme: str = "http"
    path: str = ""
    group_id: Optional[str] = None
    notes: str = ""
    credentials_ref: str = ""
    id: str = field(default_factory=new_id)
    position: int = 0

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.host = self.host.strip()
        self.scheme = self.scheme.strip().lower()
        self.type = DeviceType(self.type)
        self.port = int(self.port)
        self.path = self.path.strip()
        if self.path and not self.path.startswith("/"):
            self.path = "/" + self.path

    def validate(self) -> None:
        if not self.name:
            raise ValueError("Device name must not be empty")
        if not self.host:
            raise ValueError("Host must not be empty")
        if any(ch in self.host for ch in " /\\?#@"):
            raise ValueError("Host must be a bare host name or IP address")
        if self.scheme not in SCHEMES:
            raise ValueError("Scheme must be http or https")
        if not 1 <= self.port <= 65535:
            raise ValueError("Port must be between 1 and 65535")

    @property
    def url_host(self) -> str:
        if ":" in self.host and not self.host.startswith("["):
            return "[" + self.host + "]"
        return self.host

    @property
    def netloc(self) -> str:
        if self.port == DEFAULT_PORTS[self.scheme]:
            return self.url_host
        return "{}:{}".format(self.url_host, self.port)

    @property
    def base_url(self) -> str:
        return "{}://{}".format(self.scheme, self.netloc)

    @property
    def start_url(self) -> str:
        return self.base_url + (self.path or "/")

    @property
    def address(self) -> str:
        return "{}:{}".format(self.host, self.port)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type.value,
            "host": self.host,
            "port": self.port,
            "scheme": self.scheme,
            "path": self.path,
            "group_id": self.group_id,
            "notes": self.notes,
            "credentials_ref": self.credentials_ref,
            "position": self.position,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Device":
        allowed = {
            "id",
            "name",
            "type",
            "host",
            "port",
            "scheme",
            "path",
            "group_id",
            "notes",
            "credentials_ref",
            "position",
        }
        values = {key: value for key, value in data.items() if key in allowed}
        return cls(**values)
