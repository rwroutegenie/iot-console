"""Run the desktop app from a source checkout: python run_desktop.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "device-console" / "app"))

from device_console.desktop.app import main  # noqa: E402

raise SystemExit(main())
