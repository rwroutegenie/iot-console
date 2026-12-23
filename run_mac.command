#!/bin/bash
# Run the app from source on macOS or Linux without building it.
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv-mac" ]; then
    python3 -m venv .venv-mac
fi
source .venv-mac/bin/activate
python -m pip install -q -r requirements-desktop.txt
python run_desktop.py
