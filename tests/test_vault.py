import json

import pytest

from device_console.core.models import Device
from device_console.core.vault import (
    Credentials,
    OptionsVault,
    PassphraseVault,
    VaultLockedError,
    WrongPassphraseError,
)

FAST = 1000


def test_round_trip_and_not_plaintext(tmp_path):
    path = tmp_path / "vault.json"
    vault = PassphraseVault(path, iterations=FAST)
    vault.unlock("correct horse")
    vault.set("dev1", Credentials("admin", "s3cret-pass"))
    assert "s3cret-pass" not in path.read_text()
    assert "admin" not in path.read_text()

    again = PassphraseVault(path, iterations=FAST)
    again.unlock("correct horse")
    assert again.get("dev1") == Credentials("admin", "s3cret-pass")


def test_wrong_passphrase(tmp_path):
    path = tmp_path / "vault.json"
    PassphraseVault(path, iterations=FAST).unlock("right")
    with pytest.raises(WrongPassphraseError):
        PassphraseVault(path, iterations=FAST).unlock("wrong")


def test_locked_vault_refuses_writes(tmp_path):
    vault = PassphraseVault(tmp_path / "v.json", iterations=FAST)
    assert vault.get("x") is None
    with pytest.raises(VaultLockedError):
        vault.set("x", Credentials("a", "b"))


def test_default_and_resolve(tmp_path):
    vault = PassphraseVault(tmp_path / "v.json", iterations=FAST)
    vault.unlock("pw")
    vault.set_default(Credentials("def", "pw1"))
    vault.set("mine", Credentials("own", "pw2"))
    assert vault.resolve(Device(name="a", host="h", credentials_ref="mine")) == Credentials("own", "pw2")
    assert vault.resolve(Device(name="a", host="h", credentials_ref="missing")) == Credentials("def", "pw1")
    assert vault.resolve(Device(name="a", host="h")) == Credentials("def", "pw1")


def test_delete_entry(tmp_path):
    vault = PassphraseVault(tmp_path / "v.json", iterations=FAST)
    vault.unlock("pw")
    vault.set("a", Credentials("u", "p"))
    vault.delete("a")
    assert vault.get("a") is None
    assert json.loads((tmp_path / "v.json").read_text())["entries"] == {}


def test_options_vault():
    vault = OptionsVault(
        {
            "default_username": "root",
            "default_password": "x",
            "device_credentials": [{"name": "garage", "username": "g", "password": "gp"}],
        }
    )
    assert vault.get("garage") == Credentials("g", "gp")
    assert vault.default() == Credentials("root", "x")
    assert OptionsVault({}).default() is None
