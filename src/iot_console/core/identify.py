"""Ask a device who it is, using the device's own HTTP API (no Qt)."""

from __future__ import annotations

import base64
import http.client
import ipaddress
import json
import re
import socket
import ssl
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from html import unescape
from typing import Any, Callable, Dict, Optional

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


@dataclass(frozen=True)
class _Reply:
    status: int
    server: str
    text: str


def _open(request: urllib.request.Request, timeout: float) -> Any:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    # Devices are on the local network, so never send these requests to a proxy.
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=context),
    )
    return opener.open(request, timeout=timeout)


def _read_text(response: Any) -> str:
    try:
        body = bytes(response.read(MAX_BODY))
    except http.client.IncompleteRead as exc:
        body = bytes(exc.partial)
    if str(response.headers.get("Content-Encoding", "")).lower() == "gzip":
        try:
            # A decompressor object accepts a body that was cut off at MAX_BODY.
            body = zlib.decompressobj(31).decompress(body, MAX_BODY * 4)
        except zlib.error:
            return ""
    return body.decode("utf-8", "replace")


class _Client:
    """Small HTTP client that remembers why the last request failed."""

    def __init__(self, base: str, timeout: float, credentials: Optional[Credentials]) -> None:
        self.base = base
        self.timeout = timeout
        self.credentials = credentials
        self.error = ""

    def get(self, path: str) -> Optional[_Reply]:
        request = urllib.request.Request(self.base + path)
        # Tasmota can be set to refuse API calls that do not come from its own page.
        request.add_header("Referer", self.base + "/")
        if self.credentials is not None and self.credentials.username:
            token = "{}:{}".format(self.credentials.username, self.credentials.password).encode("utf-8")
            request.add_header("Authorization", "Basic " + base64.b64encode(token).decode("ascii"))
        try:
            with _open(request, self.timeout) as response:
                return _Reply(response.status, str(response.headers.get("Server", "")), _read_text(response))
        except urllib.error.HTTPError as exc:
            # Still an answer: the headers and body can say what the device is.
            with exc:
                try:
                    text = _read_text(exc)
                except (OSError, http.client.HTTPException):
                    text = ""
                return _Reply(exc.code, str(exc.headers.get("Server", "")), text)
        except (OSError, ValueError, http.client.HTTPException) as exc:
            self.error = str(exc) or exc.__class__.__name__
            return None

    def get_json(self, path: str) -> Optional[Dict[str, Any]]:
        reply = self.get(path)
        if reply is None:
            return None
        # Very old Tasmota versions answer "STATUS5 = {...}".
        start = reply.text.find("{")
        if start == -1:
            return None
        try:
            data = json.loads(reply.text[start:], strict=False)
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
    """Parse the reply of Tasmota's /cm API (any of Status, Status 0 and Status 5)."""
    network = status.get("StatusNET")
    general = status.get("Status")
    if not isinstance(network, dict) and not isinstance(general, dict):
        if set(status) == {"WARNING"}:
            # Tasmota's answer when a web password is set and we did not send it.
            return Identity("", "", DeviceType.TASMOTA, "Tasmota API, password needed for its name")
        return None
    hostname = ""
    if isinstance(network, dict):
        hostname = _text(network.get("Hostname"))
    name = ""
    if isinstance(general, dict):
        name = _text(general.get("DeviceName"))
        names = general.get("FriendlyName")
        if not name and isinstance(names, list) and names:
            name = _text(names[0])
    return Identity(hostname, name, DeviceType.TASMOTA, "Tasmota API")


def _title(html: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if match is None:
        return ""
    return unescape(match.group(1)).strip()


def identify_esphome(html: str) -> Optional[Identity]:
    """Recognise ESPHome's web_server page and read its title."""
    lower = html.lower()
    if "esphome" not in lower and "<esp-app" not in lower:
        return None
    return Identity("", _title(html), DeviceType.ESPHOME, "ESPHome web page")


def identify_page(server: str, html: str) -> Optional[Identity]:
    """Recognise a device from its front page and Server header alone."""
    lower = html.lower()
    title = _title(html)
    if server.lower().startswith("tasmota") or "tasmota" in lower:
        # The title is "<device name> - Main Menu", translated.
        name = title.rsplit(" - ", 1)[0] if " - " in title else ""
        return Identity("", name, DeviceType.TASMOTA, "Tasmota web page")
    esphome = identify_esphome(html)
    if esphome is not None:
        return esphome
    if "wled" in title.lower():
        return Identity("", "", DeviceType.WLED, "WLED web page")
    if "shelly" in title.lower():
        return Identity("", "", DeviceType.SHELLY, "Shelly web page")
    return None


def reverse_dns(host: str) -> str:
    try:
        return socket.gethostbyaddr(host)[0]
    except (OSError, UnicodeError):
        return ""


def _ask_wled(client: _Client) -> Optional[Identity]:
    info = client.get_json("/json/info")
    return identify_wled(info) if info is not None else None


def _ask_shelly(client: _Client) -> Optional[Identity]:
    info = client.get_json("/shelly")
    if info is None:
        return None
    settings = None
    if "gen" not in info and "type" in info:
        settings = client.get_json("/settings")
    return identify_shelly(info, settings)


def _ask_tasmota(client: _Client) -> Optional[Identity]:
    # Two short requests: the full "Status 0" is slow and large for an ESP8266.
    network = client.get_json("/cm?cmnd=Status%205")
    found = identify_tasmota(network) if network is not None else None
    if found is None or not found.hostname:
        return found
    general = client.get_json("/cm?cmnd=Status")
    named = identify_tasmota(general) if general is not None else None
    if named is None:
        return found
    return Identity(found.hostname, named.name, found.type, found.source)


_ASK: Dict[DeviceType, Callable[[_Client], Optional[Identity]]] = {
    DeviceType.WLED: _ask_wled,
    DeviceType.TASMOTA: _ask_tasmota,
    DeviceType.SHELLY: _ask_shelly,
}


def _identify(client: _Client) -> Optional[Identity]:
    page = client.get("/")
    if page is None:
        # Small devices serve one client at a time, so allow a second chance.
        page = client.get("/")
    if page is None:
        raise ResolveError("The device did not answer a web request: {}".format(client.error))
    hint = identify_page(page.server, page.text)
    if hint is not None:
        ask = _ASK.get(hint.type)
        answer = ask(client) if ask is not None else None
        if answer is None:
            return hint
        return Identity(answer.hostname, answer.name or hint.name, answer.type, answer.source)
    for ask in _ASK.values():
        answer = ask(client)
        if answer is not None:
            return answer
    return None


def resolve_identity(
    host: str,
    port: int = 80,
    scheme: str = "http",
    timeout: float = 5.0,
    credentials: Optional[Credentials] = None,
) -> Identity:
    """Work out a device's hostname, type and name. Raises ResolveError if it cannot."""
    probe = Device(name="probe", host=host, port=port, scheme=scheme)
    try:
        probe.validate()
    except ValueError as exc:
        raise ResolveError(str(exc)) from None
    found = _identify(_Client(probe.base_url, timeout, credentials))
    dns_name = ""
    if (found is None or not found.hostname) and _looks_like_ip(probe.host):
        dns_name = reverse_dns(probe.host)
    if found is None:
        if dns_name:
            return Identity(dns_name, "", DeviceType.GENERIC, "reverse DNS")
        raise ResolveError("The device answered but is not WLED, Tasmota, ESPHome or Shelly (or needs a login).")
    if not found.hostname and dns_name:
        return Identity(dns_name, found.name, found.type, found.source + " + reverse DNS")
    return found


def _looks_like_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return True
