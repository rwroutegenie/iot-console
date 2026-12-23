"""Ask a device who it is, using the device's own HTTP API (no Qt)."""

from __future__ import annotations

import base64
import http.client
import json
import socket
import ssl
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .models import Device, DeviceType
from .vault import Credentials

MAX_BODY = 262144


class ResolveError(Exception):
    """Raised when nothing useful could be learned about a host."""


@dataclass(frozen=True)
class Identity:
    hostname: str
    name: str = ""
    type: DeviceType = DeviceType.GENERIC
    source: str = ""


def _get(base: str, path: str, timeout: float, credentials: Optional[Credentials]) -> Optional[bytes]:
    request = urllib.request.Request(base + path)
    if credentials is not None and credentials.username:
        token = "{}:{}".format(credentials.username, credentials.password).encode("utf-8")
        request.add_header("Authorization", "Basic " + base64.b64encode(token).decode("ascii"))
    context = None
    if base.startswith("https"):
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            return bytes(response.read(MAX_BODY))
    except (OSError, ValueError, http.client.HTTPException):
        return None


def _get_json(base: str, path: str, timeout: float, credentials: Optional[Credentials]) -> Optional[Dict[str, Any]]:
    body = _get(base, path, timeout, credentials)
    if body is None:
        return None
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return None
    if isinstance(data, dict):
        return data
    return None


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    return ""


def _mac_tail(mac: Any) -> str:
    cleaned = _text(mac).replace(":", "").lower()
    return cleaned[-6:]


def identify_wled(info: Dict[str, Any]) -> Optional[Identity]:
    """Parse the reply of WLED's /json/info."""
    if "ver" not in info or "leds" not in info:
        return None
    hostname = _text(info.get("mdns"))
    if not hostname:
        tail = _mac_tail(info.get("mac"))
        hostname = "wled-" + tail if tail else ""
    return Identity(hostname, _text(info.get("name")), DeviceType.WLED, "WLED API")


def identify_shelly(info: Dict[str, Any], settings: Optional[Dict[str, Any]] = None) -> Optional[Identity]:
    """Parse the reply of Shelly's /shelly (Gen1 and Gen2+) and optional Gen1 /settings."""
    if "gen" in info and "id" in info:
        return Identity(_text(info.get("id")), _text(info.get("name")), DeviceType.SHELLY, "Shelly API")
    if "mac" not in info or "type" not in info:
        return None
    tail = _mac_tail(info.get("mac"))
    hostname = "{}-{}".format(_text(info.get("type")).lower(), tail)
    name = ""
    if settings is not None:
        device = settings.get("device")
        if isinstance(device, dict) and _text(device.get("hostname")):
            hostname = _text(device.get("hostname"))
        name = _text(settings.get("name"))
    return Identity(hostname, name, DeviceType.SHELLY, "Shelly API")


def identify_tasmota(status: Dict[str, Any]) -> Optional[Identity]:
    """Parse the reply of Tasmota's /cm?cmnd=Status 0."""
    network = status.get("StatusNET")
    if not isinstance(network, dict):
        return None
    hostname = _text(network.get("Hostname"))
    name = ""
    general = status.get("Status")
    if isinstance(general, dict):
        name = _text(general.get("DeviceName"))
        names = general.get("FriendlyName")
        if not name and isinstance(names, list) and names:
            name = _text(names[0])
    return Identity(hostname, name, DeviceType.TASMOTA, "Tasmota API")


def identify_esphome(html: str) -> Optional[Identity]:
    """Recognise ESPHome's web_server page and read its title."""
    if "esphome" not in html.lower():
        return None
    lower = html.lower()
    start = lower.find("<title>")
    end = lower.find("</title>")
    name = ""
    if start != -1 and end > start:
        name = html[start + len("<title>") : end].strip()
    return Identity("", name, DeviceType.ESPHOME, "ESPHome web page")


def reverse_dns(host: str) -> str:
    try:
        return socket.gethostbyaddr(host)[0]
    except (OSError, UnicodeError):
        return ""


def _probe_all(base: str, timeout: float, credentials: Optional[Credentials]) -> Optional[Identity]:
    info = _get_json(base, "/json/info", timeout, credentials)
    if info is not None:
        found = identify_wled(info)
        if found is not None:
            return found
    shelly = _get_json(base, "/shelly", timeout, credentials)
    if shelly is not None:
        settings = None
        if "gen" not in shelly:
            settings = _get_json(base, "/settings", timeout, credentials)
        found = identify_shelly(shelly, settings)
        if found is not None:
            return found
    status = _get_json(base, "/cm?cmnd=Status%200", timeout, credentials)
    if status is not None:
        found = identify_tasmota(status)
        if found is not None:
            return found
    page = _get(base, "/", timeout, credentials)
    if page is not None:
        return identify_esphome(page.decode("utf-8", "replace"))
    return None


def resolve_identity(
    host: str,
    port: int = 80,
    scheme: str = "http",
    timeout: float = 4.0,
    credentials: Optional[Credentials] = None,
) -> Identity:
    """Work out a device's hostname, type and name. Raises ResolveError if it cannot."""
    probe = Device(name="probe", host=host, port=port, scheme=scheme)
    try:
        probe.validate()
    except ValueError as exc:
        raise ResolveError(str(exc)) from None
    try:
        socket.create_connection((probe.host, probe.port), timeout=timeout).close()
    except OSError as exc:
        raise ResolveError("Cannot reach {}: {}".format(probe.address, exc)) from None
    found = _probe_all(probe.base_url, timeout, credentials)
    dns_name = reverse_dns(probe.host) if _looks_like_ip(probe.host) else ""
    if found is None:
        if dns_name:
            return Identity(dns_name, "", DeviceType.GENERIC, "reverse DNS")
        raise ResolveError("The device answered but is not WLED, Tasmota, ESPHome or Shelly (or needs a login).")
    if not found.hostname and dns_name:
        return Identity(dns_name, found.name, found.type, found.source + " + reverse DNS")
    return found


def _looks_like_ip(host: str) -> bool:
    try:
        urllib.parse.urlsplit("//" + host)
        socket.inet_pton(socket.AF_INET6 if ":" in host else socket.AF_INET, host.strip("[]"))
    except (OSError, ValueError):
        return False
    return True

