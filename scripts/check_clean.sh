#!/usr/bin/env bash
# Clean-slate check before a test run: lists leftover video writers and pipeline processes.
# Exits 0 if nothing is running, 1 otherwise.
#
# Run it on the Linux host: the host also sees the processes inside the dev container,
# so one check covers ffmpeg (host) and the ROS nodes (container). Inside the container it
# only sees the container's own processes.
set -uo pipefail

PATTERN='(^|/)(ffmpeg|v4l2_camera_node|image_publisher_node|rqt_image_view|face_recognition_node|anti_spoofing_node|attendance_manager_node)( |$)|paced_play.py|ros2 (launch|bag play|bag record)'

found=$(ps -eo pid=,args= | grep -E "$PATTERN" | grep -v -E "grep -E|check_clean" || true)

status=0
if [ -n "$found" ]; then
    echo "Leftover processes (stop them before the next run):"
    echo "$found"
    status=1
fi

DEVICE="${VIDEO_DEVICE:-/dev/video10}"
if [ -e "$DEVICE" ] && command -v fuser >/dev/null; then
    holders=$(fuser "$DEVICE" 2>/dev/null | tr -s ' ')
    if [ -n "$holders" ]; then
        echo "$DEVICE is held by PID(s):$holders"
        status=1
    fi
fi

if [ $status -eq 0 ]; then
    echo "Clean: no ffmpeg, camera, replay or face_attendance processes running."
fi
exit $status
