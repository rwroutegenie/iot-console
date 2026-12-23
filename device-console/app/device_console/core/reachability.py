"""TCP reachability checks (sync for the desktop app, async for the add-on)."""

from __future__ import annotations

import asyncio
import socket
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .models import Device


@dataclass(frozen=True)
class ReachResult:
    ok: bool
    checked_at: float
    latency_ms: Optional[float] = None
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "checked_at": self.checked_at,
            "latency_ms": self.latency_ms,
            "error": self.error,
        }


def check_device(device: Device, timeout: float = 3.0) -> ReachResult:
    started = time.monotonic()
    try:
        conn = socket.create_connection((device.host, device.port), timeout=timeout)
    except OSError as exc:
        return ReachResult(False, time.time(), None, str(exc) or exc.__class__.__name__)
    conn.close()
    return ReachResult(True, time.time(), (time.monotonic() - started) * 1000.0)


async def acheck_device(device: Device, timeout: float = 3.0) -> ReachResult:
    started = time.monotonic()
    try:
        future = asyncio.open_connection(device.host, device.port)
        _reader, writer = await asyncio.wait_for(future, timeout)
    except asyncio.TimeoutError:
        return ReachResult(False, time.time(), None, "timed out")
    except OSError as exc:
        return ReachResult(False, time.time(), None, str(exc) or exc.__class__.__name__)
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return ReachResult(True, time.time(), (time.monotonic() - started) * 1000.0)
