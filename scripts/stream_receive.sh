#!/usr/bin/env bash
# Receive the webcam stream from scripts/stream_windows.ps1 and write it into a v4l2loopback device,
# so v4l2_camera reads it like a local camera.
#
#   scripts/stream_receive.sh            # port 5000 -> /dev/video10
#   PORT=5001 VIDEO_NR=11 scripts/stream_receive.sh
#
# Order: Windows sender, then this script, then scripts/dev_container.sh and the ROS launch.
# Needs: sudo apt install ffmpeg v4l2loopback-dkms
set -euo pipefail

PORT="${PORT:-5000}"
VIDEO_NR="${VIDEO_NR:-10}"
DEVICE="/dev/video${VIDEO_NR}"

if [ ! -e "$DEVICE" ]; then
    echo "Loading v4l2loopback as $DEVICE (needed after every reboot)"
    sudo modprobe v4l2loopback video_nr="$VIDEO_NR" card_label="WinCam" exclusive_caps=1
fi

echo "Waiting for the stream on UDP port $PORT, writing to $DEVICE (Ctrl+C to stop)"
exec ffmpeg -hide_banner -fflags nobuffer -flags low_delay \
    -i "udp://0.0.0.0:${PORT}?overrun_nonfatal=1&fifo_size=500000" \
    -vf format=yuyv422 -f v4l2 "$DEVICE"
