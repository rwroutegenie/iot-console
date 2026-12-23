"""Entry point: python -m device_console.addon"""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
from typing import List, Optional

from aiohttp import web

from ..core.logging_setup import configure_logging
from ..core.settings import load_addon_options
from ..core.store import DeviceStore
from ..core.vault import OptionsVault
from .server import SUPERVISOR_PEERS, ServerConfig, create_app


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Device Web Console add-on server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("INGRESS_PORT", "8099")))
    parser.add_argument("--data-dir", default=os.environ.get("DEVICE_CONSOLE_DATA", "/data"))
    parser.add_argument("--options", default="")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    options = load_addon_options(args.options or data_dir / "options.json")

    level = str(options.get("log_level", "info"))
    log_file = str(options.get("log_file") or "")
    configure_logging(level, log_file or None)
    log = logging.getLogger("device_console.main")

    guard = SUPERVISOR_PEERS if os.environ.get("DEVICE_CONSOLE_PEER_GUARD") == "1" else None
    config = ServerConfig(
        store=DeviceStore(data_dir / "devices.db"),
        vault=OptionsVault(options),
        proxy_timeout=float(options.get("proxy_timeout", 30)),
        log_level=level,
        discovery=bool(options.get("discovery", False)),
        allowed_peers=guard,
    )
    log.info("starting on %s:%d (peer guard %s)", args.host, args.port, "on" if guard else "off")
    web.run_app(
        create_app(config),
        host=args.host,
        port=args.port,
        shutdown_timeout=10.0,
        print=None,
    )


if __name__ == "__main__":
    main()
