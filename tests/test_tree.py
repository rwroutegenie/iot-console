import pytest

from device_console.core.models import Device
from device_console.core.store import DeviceStore
from device_console.core.tree import DEVICE, GROUP, TreeService


@pytest.fixture
def tree():
    store = DeviceStore(":memory:")
    yield TreeService(store)
    store.close()


def test_build_nested(tree):
    home = tree.add_group("Home")
    lounge = tree.add_group("Lounge", home.id)
    tree.add_device(Device(name="Lamp", host="a", group_id=lounge.id))
    tree.add_device(Device(name="Loose", host="b"))
    roots = tree.build()
    assert [(n.kind, n.name) for n in roots] == [(GROUP, "Home"), (DEVICE, "Loose")]
    assert roots[0].children[0].children[0].name == "Lamp"


def test_move_device_between_groups(tree):
    a = tree.add_group("A")
    b = tree.add_group("B")
    device = tree.add_device(Device(name="D", host="h", group_id=a.id))
    tree.move_device(device.id, b.id)
    assert tree.store.get_device(device.id).group_id == b.id
    tree.move_device(device.id, None)
    assert tree.store.get_device(device.id).group_id is None


def test_rename(tree):
    group = tree.add_group("Old")
    tree.rename_group(group.id, "New")
    assert tree.store.get_group(group.id).name == "New"
    device = tree.add_device(Device(name="x", host="h"))
    tree.rename_device(device.id, " y ")
    assert tree.store.get_device(device.id).name == "y"
    with pytest.raises(ValueError):
        tree.rename_group(group.id, "  ")


def test_json_shape(tree):
    group = tree.add_group("G")
    tree.add_device(Device(name="D", host="h", group_id=group.id))
    data = tree.to_json()
    assert data[0]["kind"] == "group"
    assert data[0]["children"][0]["kind"] == "device"
    assert data[0]["children"][0]["host"] == "h"


def test_count_below(tree):
    group = tree.add_group("G")
    sub = tree.add_group("S", group.id)
    tree.add_device(Device(name="1", host="h", group_id=group.id))
    tree.add_device(Device(name="2", host="h", group_id=sub.id))
    assert tree.count_below(group.id) == 2


def test_positions_follow_insert_order(tree):
    for name in ("b", "a", "c"):
        tree.add_group(name)
    assert [n.name for n in tree.build()] == ["b", "a", "c"]
