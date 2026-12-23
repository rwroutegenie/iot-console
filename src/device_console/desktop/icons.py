"""Programmatic icons: a coloured badge per device type with a state dot."""

from __future__ import annotations

from typing import Any, Dict, Tuple

from ..core.models import DeviceType
from .qt_compat import Qt, QtCore, QtGui, QtWidgets, qenum

TYPE_COLORS = {
    DeviceType.WLED: "#2f80ed",
    DeviceType.TASMOTA: "#1f9d55",
    DeviceType.ESPHOME: "#444444",
    DeviceType.SHELLY: "#d98324",
    DeviceType.GENERIC: "#7a5af8",
}
STATE_COLORS = {
    "unknown": "#9aa1b0",
    "online": "#1f9d55",
    "offline": "#d14343",
    "connected": "#2f6fed",
}

_cache: Dict[Tuple[str, str], Any] = {}


def device_icon(device_type: DeviceType, state: str) -> Any:
    key = (device_type.value, state)
    if key in _cache:
        return _cache[key]
    size = 22
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(qenum(Qt, "GlobalColor", "transparent"))
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(qenum(QtGui.QPainter, "RenderHint", "Antialiasing"))
    painter.setPen(qenum(Qt, "PenStyle", "NoPen"))
    painter.setBrush(QtGui.QColor(TYPE_COLORS[device_type]))
    painter.drawRoundedRect(QtCore.QRectF(1, 1, 16, 16), 4, 4)
    painter.setPen(QtGui.QColor("#ffffff"))
    font = painter.font()
    font.setBold(True)
    font.setPixelSize(11)
    painter.setFont(font)
    painter.drawText(QtCore.QRectF(1, 1, 16, 16), int(qenum(Qt, "AlignmentFlag", "AlignCenter")), device_type.label[0])
    painter.setPen(QtGui.QColor("#ffffff"))
    painter.setBrush(QtGui.QColor(STATE_COLORS.get(state, STATE_COLORS["unknown"])))
    painter.drawEllipse(QtCore.QRectF(12, 12, 9, 9))
    painter.end()
    icon = QtGui.QIcon(pixmap)
    _cache[key] = icon
    return icon


def group_icon() -> Any:
    style = QtWidgets.QApplication.style()
    return style.standardIcon(qenum(QtWidgets.QStyle, "StandardPixmap", "SP_DirIcon"))
