"""Tree model shared by the desktop app and the add-on API."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .models import Device, Group
from .store import DeviceStore

GROUP = "group"
DEVICE = "device"


@dataclass
class TreeNode:
    kind: str
    id: str
    name: str
    children: List["TreeNode"] = field(default_factory=list)
    device: Optional[Device] = None

    def to_dict(self) -> Dict[str, Any]:
        if self.kind == DEVICE and self.device is not None:
            data = self.device.to_dict()
            data["kind"] = DEVICE
            return data
        return {
            "kind": GROUP,
            "id": self.id,
            "name": self.name,
            "children": [child.to_dict() for child in self.children],
        }

    def walk(self) -> List["TreeNode"]:
        nodes = [self]
        for child in self.children:
            nodes.extend(child.walk())
        return nodes


class TreeService:
    """All tree edits go through here so both frontends behave identically."""

    def __init__(self, store: DeviceStore) -> None:
        self.store = store

    def build(self) -> List[TreeNode]:
        groups = self.store.list_groups()
        devices = self.store.list_devices()
        group_ids = {group.id for group in groups}
        nodes: Dict[str, TreeNode] = {}
        for group in groups:
            nodes[group.id] = TreeNode(kind=GROUP, id=group.id, name=group.name)
        roots: List[TreeNode] = []
        for group in groups:
            node = nodes[group.id]
            if group.parent_id in nodes:
                nodes[group.parent_id].children.append(node)
            else:
                roots.append(node)
        for device in devices:
            node = TreeNode(kind=DEVICE, id=device.id, name=device.name, device=device)
            if device.group_id in group_ids and device.group_id is not None:
                nodes[device.group_id].children.append(node)
            else:
                roots.append(node)
        return roots

    def to_json(self) -> List[Dict[str, Any]]:
        return [node.to_dict() for node in self.build()]

    # ----- groups -----

    def add_group(self, name: str, parent_id: Optional[str] = None) -> Group:
        return self.store.add_group(Group(name=name, parent_id=parent_id))

    def rename_group(self, group_id: str, name: str) -> Group:
        return self.store.rename_group(group_id, name)

    def move_group(self, group_id: str, parent_id: Optional[str]) -> Group:
        return self.store.move_group(group_id, parent_id)

    def delete_group(self, group_id: str) -> None:
        self.store.delete_group(group_id)

    # ----- devices -----

    def add_device(self, device: Device) -> Device:
        return self.store.add_device(device)

    def update_device(self, device: Device) -> Device:
        return self.store.update_device(device)

    def rename_device(self, device_id: str, name: str) -> Device:
        device = self.store.get_device(device_id)
        device.name = name.strip()
        return self.store.update_device(device)

    def move_device(self, device_id: str, group_id: Optional[str]) -> Device:
        return self.store.move_device(device_id, group_id)

    def delete_device(self, device_id: str) -> None:
        self.store.delete_device(device_id)

    def count_below(self, group_id: str) -> int:
        """Number of devices that deleting this group would also delete."""
        for root in self.build():
            for node in root.walk():
                if node.kind == GROUP and node.id == group_id:
                    return sum(1 for item in node.walk() if item.kind == DEVICE)
        return 0
