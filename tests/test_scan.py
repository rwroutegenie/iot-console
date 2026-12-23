import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import device_console.core.scan as scan
from device_console.core.models import DeviceType


def test_parse_subnet_lists_hosts():
    hosts = scan.parse_subnet("192.168.1.0/30")
    assert hosts == ["192.168.1.1", "192.168.1.2"]


def test_parse_subnet_accepts_host_bits():
    assert len(scan.parse_subnet("10.0.0.5/24")) == 254


@pytest.mark.parametrize("text", ["nonsense", "10.0.0.0/8", "fe80::/64", ""])
def test_parse_subnet_rejects_bad_input(text):
    with pytest.raises(ValueError):
        scan.parse_subnet(text)


def test_local_subnet_is_a_cidr():
    assert "/" in scan.local_subnet()


def test_probe_host_identifies_wled(monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/json/info":
                self.send_response(200)
                self.end_headers()
                info = {"ver": "0.14", "leds": {}, "name": "Strip", "mac": "aabbccddeeff"}
                self.wfile.write(json.dumps(info).encode())
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *args: object) -> None:
            return

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(scan, "WEB_PORT", httpd.server_address[1])
    try:
        found = scan.probe_host("127.0.0.1", 1.0, 2.0)
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert found is not None
    assert (found.name, found.type) == ("Strip", DeviceType.WLED)


def test_probe_host_returns_none_when_closed(monkeypatch):
    monkeypatch.setattr(scan, "WEB_PORT", 1)
    assert scan.probe_host("127.0.0.1", 0.3, 0.3) is None


def test_scan_subnet_reports_progress(monkeypatch):
    monkeypatch.setattr(scan, "WEB_PORT", 1)
    seen = []
    result = scan.scan_subnet("127.0.0.0/30", lambda done, total: seen.append((done, total)), connect_timeout=0.3)
    assert result == []
    assert seen[-1] == (2, 2)
