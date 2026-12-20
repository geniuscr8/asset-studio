#!/usr/bin/env python3
"""Regenerate brand assets (web icons + Android mipmaps) from the logo lockups.

Usage:
    python3 scripts/build_brand_assets.py [--orange PATH] [--yellow PATH]

Defaults point at the files in /storage/emulated/0/Download. Requires ffmpeg.
The monogram is located automatically: the topmost content band of the lockup
(split at the first long transparent gap) is cropped and padded to a square.
"""
from __future__ import annotations

import argparse
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / 'debug' / 'icons'
RES = ROOT / 'android' / 'app' / 'src' / 'main' / 'res'

DEFAULT_ORANGE = '/storage/emulated/0/Download/Asset Studio Glossy Monogram Logo.png'
DEFAULT_YELLOW = '/storage/emulated/0/Download/Glossy Asset Studio Logo.png'


def png_size(path: str | Path) -> tuple[int, int]:
    with open(path, 'rb') as fh:
        head = fh.read(33)
    if head[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError(f'not a PNG: {path}')
    return struct.unpack('>II', head[16:24])


def ffmpeg(*args: str) -> None:
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *args], check=True)


def rgba(path: str | Path) -> tuple[int, int, bytes]:
    w, h = png_size(path)
    raw = subprocess.run(
        ['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'],
        capture_output=True, check=True,
    ).stdout
    return w, h, raw


def monogram_box(path: str | Path, threshold: int = 8, gap_rows: int = 12) -> tuple[int, int, int, int]:
    """Topmost content band of the lockup -> (x, y, w, h)."""
    w, h, raw = rgba(path)
    alpha = raw[3::4]
    filled = [any(a > threshold for a in alpha[y * w:(y + 1) * w]) for y in range(h)]

    top = next((y for y, f in enumerate(filled) if f), None)
    if top is None:
        raise ValueError(f'empty image: {path}')
    bottom = top
    empty_run = 0
    for y in range(top, h):
        if filled[y]:
            empty_run = 0
            bottom = y
        else:
            empty_run += 1
            if empty_run >= gap_rows:
                break

    xs = [x for y in range(top, bottom + 1) for x in range(w) if alpha[y * w + x] > threshold]
    left, right = min(xs), max(xs)
    return left, top, right - left + 1, bottom - top + 1


def square_master(src: str | Path, out: Path, size: int = 512) -> None:
    x, y, w, h = monogram_box(src)
    side = max(w, h)
    pad_x = (side - w) // 2
    pad_y = (side - h) // 2
    ffmpeg(
        '-i', str(src),
        '-vf', f'crop={w}:{h}:{x}:{y},pad={side}:{side}:{pad_x}:{pad_y}:color=black@0,scale={size}:{size}:flags=lanczos',
        '-frames:v', '1', '-pix_fmt', 'rgba', str(out),
    )


def lockup(src: str | Path, out: Path, width: int = 480) -> None:
    ffmpeg('-i', str(src), '-vf', f'scale={width}:-1:flags=lanczos', '-frames:v', '1', '-pix_fmt', 'rgba', str(out))


def compose(master: Path, size: int, inner: int, offset: int, out: Path) -> None:
    ffmpeg(
        '-f', 'lavfi', '-i', f'color=c=0xFFF7F0:s={size}x{size}:d=1',
        '-i', str(master),
        '-filter_complex', f'[1]scale={inner}:{inner}:flags=lanczos[m];[0][m]overlay={offset}:{offset}',
        '-frames:v', '1', '-pix_fmt', 'rgba', str(out),
    )


def pad_icon(master: Path, size: int, inner: int, offset: int, out: Path) -> None:
    ffmpeg(
        '-f', 'lavfi', '-i', f'color=c=black@0.0:s={size}x{size}:d=1,format=rgba',
        '-i', str(master),
        '-filter_complex', f'[1]scale={inner}:{inner}:flags=lanczos[m];[0][m]overlay={offset}:{offset}:format=auto',
        '-frames:v', '1', '-pix_fmt', 'rgba', str(out),
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--orange', default=DEFAULT_ORANGE)
    ap.add_argument('--yellow', default=DEFAULT_YELLOW)
    args = ap.parse_args()

    ICONS.mkdir(parents=True, exist_ok=True)
    work = ROOT / 'scripts' / 'brand'
    work.mkdir(parents=True, exist_ok=True)

    # theme lockups for the header
    lockup(args.orange, ICONS / 'logo-lockup-dark.png')
    lockup(args.yellow, ICONS / 'logo-lockup-light.png')

    # square monogram master (from the orange lockup)
    master = work / 'mark-master.png'
    square_master(args.orange, master)

    # transparent marks used in the UI
    for size in (256, 128):
        ffmpeg('-i', str(master), '-vf', f'scale={size}:{size}:flags=lanczos',
               '-frames:v', '1', '-pix_fmt', 'rgba', str(ICONS / f'mark-{size}.png'))

    # PWA / app icons on a warm-white background
    compose(master, 512, 430, 41, ICONS / 'icon-512.png')
    compose(master, 192, 161, 16, ICONS / 'icon-192.png')
    compose(master, 180, 151, 15, ICONS / 'apple-touch-icon.png')

    # Android adaptive icon foregrounds
    for density, size in (('mdpi', 108), ('hdpi', 162), ('xhdpi', 216), ('xxhdpi', 324), ('xxxhdpi', 432)):
        inner = round(size * 0.6)
        offset = (size - inner) // 2
        target = RES / f'mipmap-{density}' / 'ic_launcher_foreground.png'
        target.parent.mkdir(parents=True, exist_ok=True)
        pad_icon(master, size, inner, offset, target)

    print('brand assets regenerated')


if __name__ == '__main__':
    main()
