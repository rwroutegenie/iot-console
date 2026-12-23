#!/bin/bash
# Double-click in Finder (or run ./build_mac.command) to build DeviceConsole.app.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 was not found. Install Python 3.9 or newer from python.org or Homebrew."
    read -r -p "Press Return to close."
    exit 1
fi

if [ ! -d ".venv-mac" ]; then
    python3 -m venv .venv-mac
fi
source .venv-mac/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements-desktop.txt
python packaging/build_desktop.py --name DeviceConsole --qt pyqt6

echo
echo "Built: $(pwd)/dist/DeviceConsole.app"
echo "If macOS says the app is damaged or from an unidentified developer, run:"
echo "  xattr -dr com.apple.quarantine dist/DeviceConsole.app"
open dist
read -r -p "Press Return to close."
