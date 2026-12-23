"""Credential vaults.

* PassphraseVault: desktop mode. Entries are Fernet tokens under a key derived
  from the user's passphrase with PBKDF2-HMAC-SHA256.
* OptionsVault: add-on mode. Read-only view of the add-on options, so secrets
  are never written to the database.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

from cryptography.fernet import Fernet, InvalidToken

from .models import Device

DEFAULT_ITERATIONS = 600_000
_CHECK_PLAINTEXT = b"device-console-vault-v1"


class VaultError(Exception):
    pass


class WrongPassphraseError(VaultError):
    pass


class VaultLockedError(VaultError):
    pass


@dataclass(frozen=True)
class Credentials:
    username: str
    password: str


class CredentialVault:
    """Interface. Subclasses override what they support."""

    writable = False

    def get(self, ref: str) -> Optional[Credentials]:
        raise NotImplementedError

    def default(self) -> Optional[Credentials]:
        raise NotImplementedError

    def resolve(self, device: Device) -> Optional[Credentials]:
        if device.credentials_ref:
            found = self.get(device.credentials_ref)
            if found is not None:
                return found
        return self.default()


class NullVault(CredentialVault):
    def get(self, ref: str) -> Optional[Credentials]:
        return None

    def default(self) -> Optional[Credentials]:
        return None


class OptionsVault(CredentialVault):
    """Credentials taken from the add-on options."""

    def __init__(self, options: Mapping[str, Any]) -> None:
        self._entries: Dict[str, Credentials] = {}
        for item in options.get("device_credentials") or []:
            name = str(item.get("name", "")).strip()
            if name:
                self._entries[name] = Credentials(str(item.get("username", "")), str(item.get("password", "")))
        username = str(options.get("default_username") or "")
        password = str(options.get("default_password") or "")
        self._default = Credentials(username, password) if username else None

    def get(self, ref: str) -> Optional[Credentials]:
        return self._entries.get(ref)

    def default(self) -> Optional[Credentials]:
        return self._default


def _derive_key(passphrase: str, salt: bytes, iterations: int) -> bytes:
    raw = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iterations, dklen=32)
    return base64.urlsafe_b64encode(raw)


class PassphraseVault(CredentialVault):
    writable = True

    def __init__(self, path: Union[str, Path], iterations: int = DEFAULT_ITERATIONS) -> None:
        self.path = Path(path)
        self._iterations = iterations
        self._fernet: Optional[Fernet] = None
        self._entries: Dict[str, str] = {}
        self._default: Optional[str] = None
        self._salt = b""

    @property
    def exists(self) -> bool:
        return self.path.exists()

    @property
    def unlocked(self) -> bool:
        return self._fernet is not None

    def unlock(self, passphrase: str) -> None:
        """Unlock the vault, creating it on first use."""
        if not passphrase:
            raise WrongPassphraseError("Passphrase must not be empty")
        if not self.path.exists():
            self._salt = os.urandom(16)
            self._fernet = Fernet(_derive_key(passphrase, self._salt, self._iterations))
            self._entries = {}
            self._default = None
            self._save()
            return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        salt = base64.b64decode(data["salt"])
        iterations = int(data["iterations"])
        fernet = Fernet(_derive_key(passphrase, salt, iterations))
        try:
            check = fernet.decrypt(data["check"].encode("ascii"))
        except InvalidToken as exc:
            raise WrongPassphraseError("Wrong passphrase") from exc
        if check != _CHECK_PLAINTEXT:
            raise WrongPassphraseError("Wrong passphrase")
        self._salt = salt
        self._iterations = iterations
        self._fernet = fernet
        self._entries = dict(data.get("entries", {}))
        self._default = data.get("default")

    def lock(self) -> None:
        self._fernet = None
        self._entries = {}
        self._default = None

    def _require(self) -> Fernet:
        if self._fernet is None:
            raise VaultLockedError("Vault is locked")
        return self._fernet

    def _encode(self, credentials: Credentials) -> str:
        payload = json.dumps({"u": credentials.username, "p": credentials.password}).encode("utf-8")
        return self._require().encrypt(payload).decode("ascii")

    def _decode(self, token: str) -> Credentials:
        payload = json.loads(self._require().decrypt(token.encode("ascii")))
        return Credentials(payload["u"], payload["p"])

    def _save(self) -> None:
        fernet = self._require()
        data = {
            "version": 1,
            "kdf": "pbkdf2-sha256",
            "iterations": self._iterations,
            "salt": base64.b64encode(self._salt).decode("ascii"),
            "check": fernet.encrypt(_CHECK_PLAINTEXT).decode("ascii"),
            "entries": self._entries,
            "default": self._default,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(str(temp), str(self.path))

    def get(self, ref: str) -> Optional[Credentials]:
        if not self.unlocked:
            return None
        token = self._entries.get(ref)
        if token is None:
            return None
        return self._decode(token)

    def default(self) -> Optional[Credentials]:
        if not self.unlocked or self._default is None:
            return None
        return self._decode(self._default)

    def set(self, ref: str, credentials: Credentials) -> None:
        self._require()
        self._entries[ref] = self._encode(credentials)
        self._save()

    def delete(self, ref: str) -> None:
        self._require()
        if ref in self._entries:
            del self._entries[ref]
            self._save()

    def set_default(self, credentials: Optional[Credentials]) -> None:
        self._require()
        self._default = None if credentials is None else self._encode(credentials)
        self._save()

    def refs(self) -> List[str]:
        return sorted(self._entries)
