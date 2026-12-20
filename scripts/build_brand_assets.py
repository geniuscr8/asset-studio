#!/usr/bin/env python3
"""Regenerate brand assets (web icons + Android mipmaps) from the logo files.

Usage:
    python3 scripts/build_brand_assets.py [--lockup PATH] [--mark PATH]

Defaults point at the files in /storage/emulated/0/Download. Requires ffmpeg.

The lockup is the wide emblem + wordmark used in the header; the mark is the
square emblem used for favicons, PWA icons, the intro slide and the Android
launcher icon. Both sources are transparent PNGs and are cropped to their
content bounding box before scaling.
"""
from __future__ import annotations

import argparse
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / 'debug' / 'icons'
RES = ROOT / 'android' / 'app' / 'src' / 'main' / 'res'

DEFAULT_LOCKUP = '/storage/emulated/0/Download/Assets Studio Neon Emblem.png'
DEFAULT_MARK = '/storage/emulated/0/Download/Glossy A-S Media Emblem.png'

WARM_WHITE = '0xFFF7F0'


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


def content_box(path: str | Path, threshold: int = 8) -> tuple[int, int, int, int]:
    """Alpha bounding box of the visible content -> (x, y, w, h)."""
    w, h, raw = rgba(path)
    alpha = raw[3::4]
    xs: list[int] = []
    ys: list[int] = []
    for y in range(h):
        row = alpha[y * w:(y + 1) * w]
        if any(a > threshold for a in row):
            ys.append(y)
            xs.extend(x for x, a in enumerate(row) if a > threshold)
    if not xs:
        raise ValueError(f'empty image: {path}')
    left, right = min(xs), max(xs)
    return left, ys[0], right - left + 1, ys[-1] - ys[0] + 1


def crop_scale(src: str | Path, out: Path, width: int) -> None:
    """Crop to the content box, then scale to the requested width."""
    x, y, w, h = content_box(src)
    ffmpeg(
        '-i', str(src),
        '-vf', f'crop={w}:{h}:{x}:{y},scale={width}:-1:flags=lanczos',
        '-frames:v', '1', '-pix_fmt', 'rgba', str(out),
    )


def square_master(src: str | Path, out: Path, size: int = 512) -> None:
    """Crop to the content box, pad to a square, scale to `size`."""
    x, y, w, h = content_box(src)
    side = max(w, h)
    pad_x = (side - w) // 2
    pad_y = (side - h) // 2
    ffmpeg(
        '-i', str(src),
        '-vf', f'crop={w}:{h}:{x}:{y},pad={side}:{side}:{pad_x}:{pad_y}:color=black@0,scale={size}:{size}:flags=lanczos',
        '-frames:v', '1', '-pix_fmt', 'rgba', str(out),
    )


def compose(master: Path, size: int, inner: int, offset: int, out: Path) -> None:
    """Mark centered on a warm-white tile."""
    ffmpeg(
        '-f', 'lavfi', '-i', f'color=c={WARM_WHITE}:s={size}x{size}:d=1',
        '-i', str(master),
        '-filter_complex', f'[1]scale={inner}:{inner}:flags=lanczos[m];[0][m]overlay={offset}:{offset}',
        '-frames:v', '1', '-pix_fmt', 'rgba', str(out),
    )


def pad_icon(master: Path, size: int, inner: int, offset: int, out: Path) -> None:
    """Mark centered on a transparent tile (Android adaptive foreground)."""
    ffmpeg(
        '-f', 'lavfi', '-i', f'color=c=black@0.0:s={size}x{size}:d=1,format=rgba',
        '-i', str(master),
        '-filter_complex', f'[1]scale={inner}:{inner}:flags=lanczos[m];[0][m]overlay={offset}:{offset}:format=auto',
        '-frames:v', '1', '-pix_fmt', 'rgba', str(out),
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--lockup', default=DEFAULT_LOCKUP)
    ap.add_argument('--mark', default=DEFAULT_MARK)
    args = ap.parse_args()

    ICONS.mkdir(parents=True, exist_ok=True)
    work = ROOT / 'scripts' / 'brand'
    work.mkdir(parents=True, exist_ok=True)

    # header lockup (wide, transparent)
    crop_scale(args.lockup, ICONS / 'logo-lockup.png', width=640)

    # square emblem master
    master = work / 'mark-master.png'
    square_master(args.mark, master)

    # transparent marks used in the UI
    for size in (256, 128):
        ffmpeg('-i', str(master), '-vf', f'scale={size}:{size}:flags=lanczos',
               '-frames:v', '1', '-pix_fmt', 'rgba', str(ICONS / f'mark-{size}.png'))

    # transparent browser favicon
    ffmpeg('-i', str(master), '-vf', 'scale=64:64:flags=lanczos',
           '-frames:v', '1', '-pix_fmt', 'rgba', str(ICONS / 'favicon.png'))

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
