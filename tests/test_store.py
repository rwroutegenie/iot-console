import pytest

from device_console.core.models import Device, DeviceType, Group
from device_console.core.store import DeviceStore, NotFoundError


@pytest.fixture
def store(tmp_path):
    db = DeviceStore(tmp_path / "devices.db")
    yield db
    db.close()


def test_device_round_trip(store):
    group = store.add_group(Group(name="Lounge"))
    device = Device(name="Strip", host="10.0.0.5", type=DeviceType.WLED, group_id=group.id, path="json")
    store.add_device(device)
    loaded = store.get_device(device.id)
    assert loaded.name == "Strip"
    assert loaded.type is DeviceType.WLED
    assert loaded.path == "/json"
    assert loaded.group_id == group.id


def test_persists_between_opens(tmp_path):
    first = DeviceStore(tmp_path / "x.db")
    first.add_device(Device(name="A", host="h"))
    first.close()
    second = DeviceStore(tmp_path / "x.db")
    assert [d.name for d in second.list_devices()] == ["A"]
    second.close()


def test_close_is_idempotent(tmp_path):
    db = DeviceStore(tmp_path / "x.db")
    db.close()
    db.close()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": "", "host": "h"},
        {"name": "n", "host": ""},
        {"name": "n", "host": "bad host"},
        {"name": "n", "host": "h", "port": 0},
        {"name": "n", "host": "h", "scheme": "ftp"},
    ],
)
def test_invalid_devices_rejected(store, kwargs):
    with pytest.raises(ValueError):
        store.add_device(Device(**kwargs))


def test_unknown_group_rejected(store):
    with pytest.raises(NotFoundError):
        store.add_device(Device(name="n", host="h", group_id="nope"))


def test_delete_group_cascades(store):
    parent = store.add_group(Group(name="Home"))
    child = store.add_group(Group(name="Garage", parent_id=parent.id))
    store.add_device(Device(name="Door", host="h", group_id=child.id))
    store.delete_group(parent.id)
    assert store.list_groups() == []
    assert store.list_devices() == []


def test_group_cannot_move_into_itself(store):
    parent = store.add_group(Group(name="A"))
    child = store.add_group(Group(name="B", parent_id=parent.id))
    with pytest.raises(ValueError):
        store.move_group(parent.id, child.id)
    with pytest.raises(ValueError):
        store.move_group(parent.id, parent.id)


def test_urls():
    assert Device(name="n", host="h").base_url == "http://h"
    assert Device(name="n", host="h", port=8080).base_url == "http://h:8080"
    assert Device(name="n", host="h", scheme="https", port=443).base_url == "https://h"
    assert Device(name="n", host="fe80::1").base_url == "http://[fe80::1]"
    assert Device(name="n", host="h", path="/a").start_url == "http://h/a"
