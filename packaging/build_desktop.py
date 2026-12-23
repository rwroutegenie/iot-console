"""Build the desktop app with PyInstaller.

Usage: python packaging/build_desktop.py --name DeviceConsole [--qt pyqt6|pyqt5]
The Qt binding that is NOT used is excluded so the two never get mixed.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "device-console" / "app"


def command(name: str, qt: str) -> List[str]:
    excluded = "PyQt5" if qt == "pyqt6" else "PyQt6"
    help_dir = APP / "device_console" / "help"
    entry = ROOT / "packaging" / "entry.py"
    return [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        name,
        "--paths",
        str(APP),
        "--add-data",
        "{}{}{}".format(help_dir, os.pathsep, "device_console/help"),
        "--exclude-module",
        excluded,
        "--exclude-module",
        "aiohttp",
        "--collect-submodules",
        "device_console",
        str(entry),
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="DeviceConsole")
    parser.add_argument("--qt", choices=["pyqt6", "pyqt5"], default="pyqt6")
    args = parser.parse_args()
    env = dict(os.environ)
    env["DEVICE_CONSOLE_QT_API"] = args.qt
    return subprocess.call(command(args.name, args.qt), cwd=str(ROOT), env=env)


if __name__ == "__main__":
    raise SystemExit(main())
