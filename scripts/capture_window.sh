#!/usr/bin/env bash
# Screen-record one window (e.g. rqt_image_view showing /face_attendance/debug_image) on the Linux host.
# Only works in an X11 session: under Wayland, x11grab records black frames. Use capture_topic.py there.
#
#   scripts/capture_window.sh demo.mkv 15      # click the window to record, records 15 s
#
# Lossless (x264 qp 0) at 15 fps, so make_gif.sh starts from a clean picture.
set -euo pipefail

if [ $# -ne 2 ]; then
    echo "usage: $0 <out.mkv> <seconds>" >&2
    exit 1
fi
OUT="$1"
DURATION="$2"

echo "Click the window to record..."
info=$(xwininfo)
x=$(awk '/Absolute upper-left X/ {print $4}' <<<"$info")
y=$(awk '/Absolute upper-left Y/ {print $4}' <<<"$info")
w=$(awk '/Width:/ {print $2}' <<<"$info")
h=$(awk '/Height:/ {print $2}' <<<"$info")
# x264 needs even dimensions.
w=$((w / 2 * 2))
h=$((h / 2 * 2))

echo "Recording ${w}x${h} at +${x},${y} for ${DURATION} s into $OUT"
ffmpeg -hide_banner -loglevel warning -f x11grab -framerate 15 -video_size "${w}x${h}" \
    -i "${DISPLAY:-:0}+${x},${y}" -t "$DURATION" -c:v libx264 -qp 0 -preset ultrafast "$OUT"
