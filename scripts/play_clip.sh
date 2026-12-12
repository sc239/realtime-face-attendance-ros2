#!/usr/bin/env bash
# Loop a recorded clip into the v4l2loopback device at its real frame rate, in place of the live stream.
# The pipeline then runs exactly as with the webcam (v4l2_camera included).
#
#   scripts/play_clip.sh ~/clips/sweep_lossless.mkv
#   VIDEO_NR=11 scripts/play_clip.sh clip.mkv
set -euo pipefail

if [ $# -ne 1 ]; then
    echo "usage: $0 <clip>" >&2
    exit 1
fi
VIDEO_NR="${VIDEO_NR:-10}"
DEVICE="/dev/video${VIDEO_NR}"

if [ ! -e "$DEVICE" ]; then
    sudo modprobe v4l2loopback video_nr="$VIDEO_NR" card_label="WinCam" exclusive_caps=1
fi

exec ffmpeg -hide_banner -re -stream_loop -1 -i "$1" -vf format=yuyv422 -f v4l2 "$DEVICE"
