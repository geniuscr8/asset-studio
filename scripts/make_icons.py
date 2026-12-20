#!/usr/bin/env python3
"""Generate the PWA icons (pure stdlib PNG writer).

Usage: python3 scripts/make_icons.py
Writes debug/icons/icon-192.png, icon-512.png and apple-touch-icon.png.
"""
import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'debug' / 'icons'
BG = (194, 65, 12)      # burnt orange
FG = (255, 255, 255)

STROKES = [
    ((0.40, 0.30), (0.24, 0.50)), ((0.24, 0.50), (0.40, 0.70)),
    ((0.60, 0.30), (0.76, 0.50)), ((0.76, 0.50), (0.60, 0.70)),
    ((0.58, 0.28), (0.42, 0.72)),
]


def seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    t = ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def render(size):
    thickness = size * 0.055
    half = thickness / 2
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            px, py = (x + 0.5) / size, (y + 0.5) / size
            dist = min(seg_dist(px, py, x1, y1, x2, y2) for (x1, y1), (x2, y2) in STROKES)
            alpha = max(0.0, min(1.0, half / size * 2 + 0.5 - dist * size))
            r = round(BG[0] + (FG[0] - BG[0]) * alpha)
            g = round(BG[1] + (FG[1] - BG[1]) * alpha)
            b = round(BG[2] + (FG[2] - BG[2]) * alpha)
            row += bytes((r, g, b, 255))
        rows.append(bytes(row))
    return png(size, size, rows)


def png(width, height, rows):
    raw = b''.join(b'\x00' + row for row in rows)

    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data +
                struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))

    ihdr = struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) +
            chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size in (('icon-192.png', 192), ('icon-512.png', 512), ('apple-touch-icon.png', 180)):
        (OUT / name).write_bytes(render(size))
        print('wrote', OUT / name)


if __name__ == '__main__':
    main()
