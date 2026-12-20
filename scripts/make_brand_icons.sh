#!/usr/bin/env bash
# Regenerate the app icons from the brand master (scripts/brand/mark-master.png).
# Requires ffmpeg. Source master: a square crop of the glossy monogram.
set -euo pipefail
cd "$(dirname "$0")/.."

MASTER=scripts/brand/mark-master.png
[ -f "$MASTER" ] || { echo "missing $MASTER" >&2; exit 1; }

compose() { # size inner offset out
  ffmpeg -hide_banner -loglevel error -y \
    -f lavfi -i "color=c=0xFFF7F0:s=$1x$1:d=1" -i "$MASTER" \
    -filter_complex "[1]scale=$2:$2:flags=lanczos[m];[0][m]overlay=$3:$3" \
    -frames:v 1 -pix_fmt rgba "$4"
}

# PWA icons (warm-white background)
compose 512 430 41 debug/icons/icon-512.png
compose 192 161 16 debug/icons/icon-192.png
compose 180 151 15 debug/icons/apple-touch-icon.png

# Transparent marks used in the UI
ffmpeg -hide_banner -loglevel error -y -i "$MASTER" -vf "scale=256:256:flags=lanczos" -pix_fmt rgba debug/icons/mark-256.png
ffmpeg -hide_banner -loglevel error -y -i "$MASTER" -vf "scale=128:128:flags=lanczos" -pix_fmt rgba debug/icons/mark-128.png

# Android adaptive icon foregrounds (monogram at ~60% inside the safe zone)
pad_icon() { # size inner offset out
  ffmpeg -hide_banner -loglevel error -y \
    -f lavfi -i "color=c=black@0.0:s=$1x$1:d=1,format=rgba" -i "$MASTER" \
    -filter_complex "[1]scale=$2:$2:flags=lanczos[m];[0][m]overlay=$3:$3:format=auto" \
    -frames:v 1 -pix_fmt rgba "$4"
}
RES=android/app/src/main/res
pad_icon 108 65 22  "$RES/mipmap-mdpi/ic_launcher_foreground.png"
pad_icon 162 97 32  "$RES/mipmap-hdpi/ic_launcher_foreground.png"
pad_icon 216 130 43 "$RES/mipmap-xhdpi/ic_launcher_foreground.png"
pad_icon 324 194 65 "$RES/mipmap-xxhdpi/ic_launcher_foreground.png"
pad_icon 432 259 86 "$RES/mipmap-xxxhdpi/ic_launcher_foreground.png"

echo "icons regenerated"
