#!/usr/bin/env bash
# Turn a video into a README-sized GIF with a generated palette (much better colours than the default).
#
#   scripts/make_gif.sh demo.mkv demo.gif                # whole clip, 480 px wide, 10 fps
#   START=2 DURATION=12 WIDTH=400 FPS=8 scripts/make_gif.sh demo.mkv demo.gif
#
# Warns when the result is over MAX_MB (default 5): lower WIDTH, FPS or DURATION and run again.
set -euo pipefail

if [ $# -ne 2 ]; then
    echo "usage: $0 <in-video> <out.gif>" >&2
    exit 1
fi
IN="$1"
OUT="$2"
START="${START:-0}"
WIDTH="${WIDTH:-480}"
FPS="${FPS:-10}"
MAX_MB="${MAX_MB:-5}"
trim=(-ss "$START")
[ -n "${DURATION:-}" ] && trim+=(-t "$DURATION")

PALETTE="$(mktemp --suffix=.png)"
trap 'rm -f "$PALETTE"' EXIT
FILTERS="fps=${FPS},scale=${WIDTH}:-1:flags=lanczos"

ffmpeg -hide_banner -loglevel error -y "${trim[@]}" -i "$IN" -vf "${FILTERS},palettegen=stats_mode=diff" "$PALETTE"
ffmpeg -hide_banner -loglevel error -y "${trim[@]}" -i "$IN" -i "$PALETTE" \
    -lavfi "${FILTERS} [x]; [x][1:v] paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle" "$OUT"

bytes=$(stat -c %s "$OUT")
echo "$OUT: $((bytes / 1024)) KiB"
if [ "$bytes" -gt $((MAX_MB * 1024 * 1024)) ]; then
    echo "Over ${MAX_MB} MB: lower WIDTH, FPS or DURATION." >&2
    exit 2
fi
