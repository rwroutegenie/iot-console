"""QTreeView with a model built from the shared core tree."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from ..core.tree import DEVICE, GROUP, TreeNode
from .icons import device_icon, group_icon
from .qt_compat import Qt, QtGui, QtWidgets, Signal, event_pos, qenum

ROLE_ID = int(qenum(Qt, "ItemDataRole", "UserRole"))
ROLE_KIND = ROLE_ID + 1


class DeviceTreeModel(QtGui.QStandardItemModel):
    def reload(self, roots: List[TreeNode], states: Dict[str, str]) -> None:
        self.clear()
        self.setHorizontalHeaderLabels(["Devices"])
        for node in roots:
            self._add(self.invisibleRootItem(), node, states)

    def _add(self, parent: Any, node: TreeNode, states: Dict[str, str]) -> None:
        item = QtGui.QStandardItem()
        item.setData(node.id, ROLE_ID)
        item.setData(node.kind, ROLE_KIND)
        item.setEditable(False)
        if node.kind == GROUP:
            item.setText(node.name)
            item.setIcon(group_icon())
        elif node.device is not None:
            state = states.get(node.id, "unknown")
            item.setText("{}   {}".format(node.name, node.device.address))
            item.setToolTip("{} - {} - {}".format(node.device.type.label, node.device.start_url, state))
            item.setIcon(device_icon(node.device.type, state))
        parent.appendRow(item)
        for child in node.children:
            self._add(item, child, states)


class DeviceTreeView(QtWidgets.QTreeView):
    """Emits dropped(kind, id, target_group_id) and leaves the model to the app."""

    dropped = Signal(str, str, object)

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(qenum(QtWidgets.QAbstractItemView, "DragDropMode", "DragDrop"))
        self.setDefaultDropAction(qenum(Qt, "DropAction", "MoveAction"))
        self.setContextMenuPolicy(qenum(Qt, "ContextMenuPolicy", "CustomContextMenu"))
        self.setEditTriggers(qenum(QtWidgets.QAbstractItemView, "EditTrigger", "NoEditTriggers"))

    def expanded_groups(self) -> Set[str]:
        found: Set[str] = set()
        model = self.model()

        def visit(parent: Any) -> None:
            for row in range(model.rowCount(parent)):
                index = model.index(row, 0, parent)
                if self.isExpanded(index):
                    found.add(str(index.data(ROLE_ID)))
                visit(index)

        visit(self.rootIndex())
        return found

    def restore_expanded(self, ids: Set[str]) -> None:
        model = self.model()

        def visit(parent: Any) -> None:
            for row in range(model.rowCount(parent)):
                index = model.index(row, 0, parent)
                if str(index.data(ROLE_ID)) in ids:
                    self.setExpanded(index, True)
                visit(index)

        visit(self.rootIndex())

    def node_at(self, index: Any) -> Optional[Dict[str, str]]:
        if not index.isValid():
            return None
        return {"kind": str(index.data(ROLE_KIND)), "id": str(index.data(ROLE_ID))}

    def current_node(self) -> Optional[Dict[str, str]]:
        return self.node_at(self.currentIndex())

    def dropEvent(self, event: Any) -> None:
        source = self.node_at(self.currentIndex())
        target_index = self.indexAt(event_pos(event))
        target_group: Optional[str] = None
        if target_index.isValid():
            if str(target_index.data(ROLE_KIND)) == GROUP:
                target_group = str(target_index.data(ROLE_ID))
            else:
                parent = target_index.parent()
                if parent.isValid():
                    target_group = str(parent.data(ROLE_ID))
        # Ignore the action so Qt does not delete the source row itself.
        event.setDropAction(qenum(Qt, "DropAction", "IgnoreAction"))
        event.accept()
        if source is not None and source["id"] != target_group:
            self.dropped.emit(source["kind"], source["id"], target_group)


__all__ = ["DEVICE", "GROUP", "DeviceTreeModel", "DeviceTreeView", "ROLE_ID", "ROLE_KIND"]
