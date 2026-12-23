"""Generate device-console/icon.png (128x128) and logo.png (250x100) without extra dependencies."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Callable, List, Tuple

Pixel = Tuple[int, int, int, int]
BG: Pixel = (47, 111, 237, 255)
FG: Pixel = (255, 255, 255, 255)
CLEAR: Pixel = (0, 0, 0, 0)


def write_png(path: Path, width: int, height: int, shade: Callable[[int, int], Pixel]) -> None:
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            rows.extend(bytes(shade(x, y)))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    signature = b"\x89PNG\r\n\x1a\n"
    png = signature + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def make_shader(width: int, height: int) -> Callable[[int, int], Pixel]:
    scale = min(width, height) / 128.0
    ox = (width - 128 * scale) / 2
    oy = (height - 128 * scale) / 2
    nodes: List[Tuple[float, float]] = [(64, 40), (30, 92), (98, 92)]

    def shade(px: int, py: int) -> Pixel:
        x = (px - ox) / scale
        y = (py - oy) / scale
        if not (4 <= x <= 124 and 4 <= y <= 124):
            return CLEAR
        for cx, cy in nodes:
            if (x - cx) ** 2 + (y - cy) ** 2 <= 14**2:
                return FG
        for (ax, ay), (bx, by) in ((nodes[0], nodes[1]), (nodes[0], nodes[2]), (nodes[1], nodes[2])):
            dx, dy = bx - ax, by - ay
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
            if (x - (ax + t * dx)) ** 2 + (y - (ay + t * dy)) ** 2 <= 3.5**2:
                return FG
        return BG

    return shade


def main() -> None:
    target = Path(__file__).resolve().parents[1] / "device-console"
    write_png(target / "icon.png", 128, 128, make_shader(128, 128))
    write_png(target / "logo.png", 250, 100, make_shader(250, 100))


if __name__ == "__main__":
    main()
