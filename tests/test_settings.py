import json

from iot_console.core.models import Device
from iot_console.core.settings import migrate_data_dir
from iot_console.core.store import DeviceStore
from iot_console.core.vault import _CHECK_PLAINTEXT


def test_old_data_folder_is_moved(tmp_path):
    old = tmp_path / "DeviceConsole"
    new = tmp_path / "IoTConsole"
    old.mkdir()
    store = DeviceStore(old / "devices.db")
    store.add_device(Device(name="Strip", host="10.0.0.5"))
    store.close()
    (old / "settings.json").write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    assert migrate_data_dir(new, old) == new
    assert not old.exists()
    moved = DeviceStore(new / "devices.db")
    assert [device.name for device in moved.list_devices()] == ["Strip"]
    moved.close()


def test_existing_new_folder_is_never_replaced(tmp_path):
    old = tmp_path / "DeviceConsole"
    new = tmp_path / "IoTConsole"
    old.mkdir()
    new.mkdir()
    assert migrate_data_dir(new, old) == new
    assert old.exists()


def test_old_folder_stays_in_use_when_the_move_fails(tmp_path, monkeypatch):
    old = tmp_path / "DeviceConsole"
    old.mkdir()

    def refuse(self, target):
        raise PermissionError("in use")

    monkeypatch.setattr(type(old), "rename", refuse)
    assert migrate_data_dir(tmp_path / "IoTConsole", old) == old


def test_fresh_install_uses_the_new_folder(tmp_path):
    new = tmp_path / "IoTConsole"
    assert migrate_data_dir(new, tmp_path / "DeviceConsole") == new


def test_vault_check_text_survives_the_rename():
    assert _CHECK_PLAINTEXT == b"device-console-vault-v1"
