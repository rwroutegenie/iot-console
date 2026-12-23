from device_console.core.discovery import classify, instance_name, make_found
from device_console.core.models import DeviceType


def test_classify_by_service_type():
    assert classify("_wled._tcp.local.", "anything") == DeviceType.WLED
    assert classify("_esphomelib._tcp.local.", "node") == DeviceType.ESPHOME
    assert classify("_shelly._tcp.local.", "x") == DeviceType.SHELLY


def test_classify_http_services_by_name():
    assert classify("_http._tcp.local.", "tasmota-1234") == DeviceType.TASMOTA
    assert classify("_http._tcp.local.", "shelly1-abcd") == DeviceType.SHELLY
    assert classify("_http._tcp.local.", "office-printer") == DeviceType.GENERIC


def test_instance_name_strips_service_suffix():
    assert instance_name("wled-lounge._wled._tcp.local.", "_wled._tcp.local.") == "wled-lounge"


def test_make_found_prefers_ipv4_and_skips_unknowns():
    found = make_found("_wled._tcp.local.", "wled-a._wled._tcp.local.", ["fe80::1", "10.0.0.4"], 80)
    assert found is not None
    assert (found.name, found.host, found.port) == ("wled-a", "10.0.0.4", 80)
    assert make_found("_http._tcp.local.", "printer._http._tcp.local.", ["10.0.0.8"], 80) is None
    assert make_found("_wled._tcp.local.", "wled-a._wled._tcp.local.", [], 80) is None
