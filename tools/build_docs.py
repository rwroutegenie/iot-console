"""Generate device-console/DOCS.md from the help pages (single source of truth)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "device-console" / "app"))

from device_console import helpdocs  # noqa: E402

DOCS_PATH = ROOT / "device-console" / "DOCS.md"


def main() -> None:
    DOCS_PATH.write_text(helpdocs.build_docs(), encoding="utf-8", newline="\n")
    print("wrote", DOCS_PATH)


if __name__ == "__main__":
    main()
