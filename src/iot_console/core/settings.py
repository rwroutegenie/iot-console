"""Application settings (no secrets live here)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Union

from .logging_setup import LEVELS

THEMES = ("system", "light", "dark")
APP_DIR_NAME = "IoTConsole"
OLD_APP_DIR_NAME = "DeviceConsole"


def default_data_dir(app_name: str = APP_DIR_NAME) -> Path:
    override = os.environ.get("IOT_CONSOLE_DATA")
    if override:
        return Path(override)
    home = Path.home()
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", str(home / "AppData" / "Roaming")))
    elif sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(home / ".local" / "share")))
    return base / app_name


def migrate_data_dir(new: Path, old: Path) -> Path:
    """Move the data folder from before the app was renamed. Returns the folder to use.

    If the move fails (for example the old app is still open), the old folder
    stays in use so that no devices or passwords seem to vanish.
    """
    if new.exists() or not old.is_dir():
        return new
    try:
        old.rename(new)
    except OSError:
        return old
    return new


@dataclass
class Settings:
    theme: str = "system"
    log_level: str = "info"
    log_file: str = ""
    network_timeout: int = 30
    discovery: bool = False

    def normalised(self) -> "Settings":
        theme = self.theme if self.theme in THEMES else "system"
        level = self.log_level.lower() if self.log_level.lower() in LEVELS else "info"
        timeout = min(max(int(self.network_timeout), 1), 600)
        return Settings(theme, level, self.log_file, timeout, bool(self.discovery))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Settings":
        base = cls()
        values = {key: data[key] for key in asdict(base) if key in data}
        return cls(**values).normalised()


class SettingsFile:
    def __init__(self, path: Union[str, Path]) -> None:
        self.path = Path(path)

    def load(self) -> Settings:
        if not self.path.exists():
            return Settings()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return Settings()
        return Settings.from_dict(data)

    def save(self, settings: Settings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(asdict(settings.normalised()), indent=2)
        self.path.write_text(text, encoding="utf-8")
