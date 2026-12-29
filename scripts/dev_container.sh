#!/usr/bin/env bash
# Start the fa-dev container with the webcam loopback device, X11 for rqt and the repo, clips, bags and
# face data mounted. FA_DATA (default ~/fa_data) holds the enrolled faces and attendance.db, so they survive
# the container; it is mounted at the default paths (/root/.ros/face_attendance). Files written there by the
# container are owned by root.
#
#   scripts/dev_container.sh            # interactive shell
#   scripts/dev_container.sh ros2 ...   # run one command
#
# Build the image first:  docker build -f docker/Dockerfile.dev -t fa-dev docker/
# IMAGE (default fa-dev) picks another image, e.g. one built from a branch for the acceptance run.
# Devices cannot be added to a running container: start the stream receiver (scripts/stream_receive.sh)
# before this script, or restart the container afterwards.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VIDEO_DEVICE="${VIDEO_DEVICE:-/dev/video10}"
CLIPS="${CLIPS:-$HOME/clips}"
BAGS="${BAGS:-$HOME/bags}"
FA_DATA="${FA_DATA:-$HOME/fa_data}"
mkdir -p "$CLIPS" "$BAGS" "$FA_DATA"

devices=()
if [ -e "$VIDEO_DEVICE" ]; then
    devices+=(--device "$VIDEO_DEVICE")
else
    echo "warning: $VIDEO_DEVICE not found; live camera input will not work in this container." >&2
    echo "         Run: sudo modprobe v4l2loopback video_nr=10 card_label=WinCam exclusive_caps=1" >&2
fi
[ -e /dev/dri ] && devices+=(--device /dev/dri)

tty_flags=(-i)
[ -t 0 ] && tty_flags=(-it)

exec docker run "${tty_flags[@]}" --rm --name fa \
    --net=host --ipc=host \
    "${devices[@]}" \
    -e DISPLAY="${DISPLAY:-}" -v /tmp/.X11-unix:/tmp/.X11-unix \
    -v "$REPO":/ws/src/repo \
    -v "$CLIPS":/clips \
    -v "$BAGS":/bags \
    -v "$FA_DATA":/root/.ros/face_attendance \
    "${IMAGE:-fa-dev}" "${@:-bash}"
