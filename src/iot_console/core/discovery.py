"""Find devices on the local network with mDNS (no Qt)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .models import DeviceType

SERVICE_TYPES = (
    "_wled._tcp.local.",
    "_esphomelib._tcp.local.",
    "_shelly._tcp.local.",
    "_http._tcp.local.",
)

NAME_HINTS = (
    ("wled", DeviceType.WLED),
    ("tasmota", DeviceType.TASMOTA),
    ("esphome", DeviceType.ESPHOME),
    ("shelly", DeviceType.SHELLY),
)


class DiscoveryUnavailable(Exception):
    """Raised when the zeroconf package is not installed."""


@dataclass(frozen=True)
class Found:
    name: str
    host: str
    port: int
    type: DeviceType
    service: str = ""

    @property
    def key(self) -> str:
        return "{}:{}".format(self.host, self.port)


def classify(service_type: str, instance: str) -> DeviceType:
    """Guess the device type from the mDNS service type and instance name."""
    lowered = service_type.lower()
    if lowered.startswith("_wled."):
        return DeviceType.WLED
    if lowered.startswith("_esphomelib."):
        return DeviceType.ESPHOME
    if lowered.startswith("_shelly."):
        return DeviceType.SHELLY
    name = instance.lower()
    for hint, device_type in NAME_HINTS:
        if name.startswith(hint):
            return device_type
    return DeviceType.GENERIC


def instance_name(full_name: str, service_type: str) -> str:
    suffix = "." + service_type
    if full_name.endswith(suffix):
        return full_name[: -len(suffix)]
    return full_name


def make_found(
    service_type: str,
    full_name: str,
    addresses: List[str],
    port: int,
    properties: Optional[Dict[Any, Any]] = None,
) -> Optional[Found]:
    """Turn one resolved mDNS service into a Found, or None if it is not a known device."""
    if not addresses:
        return None
    name = instance_name(full_name, service_type)
    device_type = classify(service_type, name)
    if device_type == DeviceType.GENERIC:
        return None
    if service_type.startswith(("_wled.", "_esphomelib.", "_shelly.")):
        web_port = 80
    else:
        web_port = port or 80
    return Found(name, _prefer_ipv4(addresses), web_port, device_type, service_type)


def _prefer_ipv4(addresses: List[str]) -> str:
    for address in addresses:
        if ":" not in address:
            return address
    return addresses[0]


def discover(timeout: float = 4.0) -> List[Found]:
    """Browse the network for `timeout` seconds and return the devices that answered."""
    try:
        from zeroconf import ServiceBrowser, ServiceStateChange, Zeroconf
    except ImportError as exc:
        raise DiscoveryUnavailable("The 'zeroconf' package is not installed.") from exc
    seen: List[Any] = []

    def on_change(zeroconf: Any, service_type: str, name: str, state_change: Any) -> None:
        if state_change == ServiceStateChange.Added:
            seen.append((service_type, name))

    zc = Zeroconf()
    try:
        browser = ServiceBrowser(zc, list(SERVICE_TYPES), handlers=[on_change])
        time.sleep(timeout)
        browser.cancel()
        results: Dict[str, Found] = {}
        for service_type, name in list(seen):
            info = zc.get_service_info(service_type, name, timeout=1500)
            if info is None:
                continue
            found = make_found(service_type, name, list(info.parsed_addresses()), int(info.port or 0), info.properties)
            if found is not None and found.key not in results:
                results[found.key] = found
        return sorted(results.values(), key=lambda item: item.name.lower())
    finally:
        zc.close()
