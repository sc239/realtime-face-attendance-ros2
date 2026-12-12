#!/usr/bin/env bash
# Record the camera and pipeline topics into a rosbag2 (mcap), stopping cleanly after a fixed time.
# Run inside the dev container with the pipeline already running.
#
#   scripts/record_bag.sh m0_live_60s          # 60 s into /bags/m0_live_60s
#   scripts/record_bag.sh demo_15s 15          # 15 s
#
# Records uncompressed so it keeps up with 30 fps on a busy CPU (about 27 MB per second of 640x480 rgb8).
# Shrink afterwards for sharing, e.g. with ros2 bag convert and the mcap preset zstd_small (see README).
set -euo pipefail

if [ $# -lt 1 ] || [ $# -gt 2 ]; then
    echo "usage: $0 <name> [seconds, default 60]" >&2
    exit 1
fi
NAME="$1"
SECONDS_TO_RECORD="${2:-60}"
BAG_DIR="${BAG_DIR:-/bags}"
OUT="$BAG_DIR/$NAME"

if [ -e "$OUT" ]; then
    echo "$OUT already exists; choose another name." >&2
    exit 1
fi

echo "Recording $SECONDS_TO_RECORD s into $OUT"
# SIGINT (not the default SIGTERM) lets ros2 bag close the file properly.
timeout -s INT "$SECONDS_TO_RECORD" ros2 bag record -s mcap -o "$OUT" \
    /camera/image_raw \
    /face_attendance/faces \
    /face_attendance/faces_verified \
    /face_attendance/attendance_events \
    || [ $? -eq 124 ]

ros2 bag info "$OUT"
