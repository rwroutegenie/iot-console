import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Dict, Iterator

import pytest

from iot_console.core.identify import (
    ResolveError,
    identify_esphome,
    identify_page,
    identify_shelly,
    identify_tasmota,
    identify_wled,
    resolve_identity,
)
from iot_console.core.models import DeviceType

WLED_INFO = {"ver": "0.14.0", "leds": {"count": 30}, "name": "Lounge strip", "mac": "aabbccddeeff"}
SHELLY_GEN1 = {"type": "SHSW-1", "mac": "AABBCCDDEEFF", "auth": False}
SHELLY_GEN2 = {"id": "shellyplus1-aabbccddeeff", "name": "Heater", "gen": 2, "model": "SNSW-001X16EU"}
TASMOTA = {
    "Status": {"DeviceName": "Desk lamp", "FriendlyName": ["Lamp"]},
    "StatusNET": {"Hostname": "tasmota-123456", "IPAddress": "10.0.0.9"},
}


def test_wled_parsing():
    found = identify_wled(WLED_INFO)
    assert found is not None
    assert found.type == DeviceType.WLED
    assert found.hostname == "wled-ddeeff"
    assert found.name == "Lounge strip"
    assert identify_wled({"foo": 1}) is None


def test_shelly_parsing():
    gen1 = identify_shelly(SHELLY_GEN1, {"name": "Kitchen", "device": {"hostname": "shelly1-DDEEFF"}})
    assert gen1 is not None
    assert (gen1.hostname, gen1.name) == ("shelly1-DDEEFF", "Kitchen")
    assert identify_shelly(SHELLY_GEN1).hostname == "shsw-1-ddeeff"
    gen2 = identify_shelly(SHELLY_GEN2)
    assert gen2 is not None
    assert (gen2.hostname, gen2.name) == ("shellyplus1-aabbccddeeff", "Heater")
    assert identify_shelly({"nothing": True}) is None


def test_tasmota_parsing():
    found = identify_tasmota(TASMOTA)
    assert found is not None
    assert (found.hostname, found.name) == ("tasmota-123456", "Desk lamp")
    assert identify_tasmota({"Command": "Unknown"}) is None


def test_esphome_parsing():
    found = identify_esphome("<html><title>Porch Light</title><script src='https://oi.esphome.io/v2/www.js'>")
    assert found is not None
    assert found.name == "Porch Light"
    assert identify_esphome("<html>router</html>") is None


@pytest.fixture
def server() -> Iterator[Dict[str, object]]:
    routes: Dict[str, object] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            body = routes.get(self.path)
            if body is None:
                self.send_response(404)
                self.end_headers()
                return
            data = json.dumps(body) if isinstance(body, dict) else str(body)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(data.encode("utf-8"))

        def log_message(self, *args: object) -> None:
            return

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    routes["port"] = httpd.server_address[1]
    yield routes
    httpd.shutdown()
    httpd.server_close()


def test_resolve_wled_over_http(server):
    server["/json/info"] = WLED_INFO
    found = resolve_identity("127.0.0.1", int(server["port"]), "http", timeout=2.0)
    assert found.type == DeviceType.WLED
    assert found.name == "Lounge strip"


def test_resolve_tasmota_over_http(server):
    server["/cm?cmnd=Status%205"] = {"StatusNET": TASMOTA["StatusNET"]}
    server["/cm?cmnd=Status"] = {"Status": TASMOTA["Status"]}
    found = resolve_identity("127.0.0.1", int(server["port"]), "http", timeout=2.0)
    assert found.type == DeviceType.TASMOTA
    assert (found.hostname, found.name) == ("tasmota-123456", "Desk lamp")


def test_tasmota_behind_a_password_is_still_tasmota(server):
    server["/cm?cmnd=Status%205"] = {"WARNING": "Need user=<username>&password=<password>"}
    found = resolve_identity("127.0.0.1", int(server["port"]), "http", timeout=2.0)
    assert found.type == DeviceType.TASMOTA


def test_tasmota_is_recognised_from_its_page_alone(server):
    server["/"] = "<html><title>Desk - Main Menu</title>Tasmota 13.1.0 by Theo Arends</html>"
    found = resolve_identity("127.0.0.1", int(server["port"]), "http", timeout=2.0)
    assert (found.type, found.name) == (DeviceType.TASMOTA, "Desk")


def test_page_clues():
    assert identify_page("Tasmota/13.1.0 (ESP8266EX)", "").type == DeviceType.TASMOTA
    assert identify_page("", "<title>WLED</title>").type == DeviceType.WLED
    assert identify_page("nginx", "<title>Router</title>") is None


def test_a_system_proxy_is_not_used(server, monkeypatch):
    server["/json/info"] = WLED_INFO
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.setenv("no_proxy", "")
    found = resolve_identity("127.0.0.1", int(server["port"]), "http", timeout=2.0)
    assert found.type == DeviceType.WLED


def test_resolve_unreachable_host_raises():
    with pytest.raises(ResolveError):
        resolve_identity("127.0.0.1", 1, "http", timeout=1.0)


def test_resolve_rejects_bad_host():
    with pytest.raises(ResolveError):
        resolve_identity("not a host", 80)
