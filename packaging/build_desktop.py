"""Build the desktop app with PyInstaller.

Usage: python packaging/build_desktop.py --name IoTConsole [--qt pyqt6|pyqt5]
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
APP = ROOT / "src"


def command(name: str, qt: str) -> List[str]:
    excluded = "PyQt5" if qt == "pyqt6" else "PyQt6"
    help_dir = APP / "iot_console" / "help"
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
        "{}{}{}".format(help_dir, os.pathsep, "iot_console/help"),
        "--exclude-module",
        excluded,
        "--collect-submodules",
        "iot_console",
        "--collect-submodules",
        "zeroconf",
        str(entry),
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="IoTConsole")
    parser.add_argument("--qt", choices=["pyqt6", "pyqt5"], default="pyqt6")
    args = parser.parse_args()
    env = dict(os.environ)
    env["IOT_CONSOLE_QT_API"] = args.qt
    return subprocess.call(command(args.name, args.qt), cwd=str(ROOT), env=env)


if __name__ == "__main__":
    raise SystemExit(main())
