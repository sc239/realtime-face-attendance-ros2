#!/usr/bin/env bash
# Latency of the pipeline on a recorded bag (run in BOX, with nothing else running: scripts/check_clean.sh).
#
#   scripts/run_latency.sh <bag> <out_prefix> [warmup-s=30] [duration-s=60]
#   scripts/run_latency.sh /bags/m0_live_60s /clips/latency/base_1
#
# Starts attendance.launch.py without a camera (view off, throwaway data_dir, so nothing is written to the
# real database), waits until both models are loaded, starts scripts/latency_bench.py, then plays the bag's
# /camera/image_raw in a loop at a fixed RATE (default 10 images per second, scripts/paced_play.py), so every
# run gets the same images at the same times. RATE=bag uses `ros2 bag play` at recorded speed instead, as all
# runs before 2026-12-14 did; numbers from the two are not comparable. Writes <out_prefix>_summary.txt,
# _events.csv, _offered.csv and _launch.log. Set PIPELINE_COMMIT if the built package is not this checkout.
# FACES=<folder>: enroll copies of these faces (the folder is only read). Without it nobody is enrolled, every
# face is "unknown", and names are never reused. IDENTITY_REUSE_S=0.75 sets identity_reuse_s of the recognition node;
# the value the running node reports is written into the summary, and the run stops if it differs.
# DETECTOR_INPUT=full (or small_then_full, small) sets detector_input the same way, checked the same way.
set -euo pipefail

if [ $# -lt 2 ]; then
    sed -n '2,16p' "$0"
    exit 2
fi
BAG="$1"
OUT="$2"
WARMUP="${3:-30}"
DURATION="${4:-60}"
RATE="${RATE:-10}"
FACES="${FACES:-}"
IDENTITY_REUSE_S="${IDENTITY_REUSE_S:-}"
if [ -n "$IDENTITY_REUSE_S" ]; then
    # The node declares a double: "0" in params.yaml would be an integer and stop the node at start.
    if ! IDENTITY_REUSE_S="$(python3 -c 'import sys; print(float(sys.argv[1]))' "$IDENTITY_REUSE_S" 2>/dev/null)"; then
        echo "identity_reuse_s must be a number of seconds, such as 0.75 or 0" >&2
        exit 1
    fi
fi
DETECTOR_INPUT="${DETECTOR_INPUT:-}"
case "$DETECTOR_INPUT" in
    ""|small|full|small_then_full) ;;
    *) echo "detector_input must be small, full or small_then_full" >&2; exit 1 ;;
esac
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="$(mktemp -d /tmp/fa_latency.XXXXXX)"
mkdir -p "$(dirname "$OUT")"
LOG="${OUT}_launch.log"

NODES='face_recognition_node|anti_spoofing_node|attendance_manager_node|ros2 bag play|paced_play.py'
if pgrep -f "$NODES" >/dev/null; then
    echo "Pipeline nodes or a bag player are already running; stop them first:" >&2
    pgrep -af "$NODES" >&2
    exit 1
fi

# Each background job runs in its own process group (setsid), so cleanup stops the launch AND its nodes:
# stopping only `ros2 launch` can leave the nodes running, and a second run would then measure two pipelines.
groups=()
cleanup() {
    for g in "${groups[@]}"; do kill -TERM -- "-$g" 2>/dev/null || true; done
    for _ in $(seq 1 20); do pgrep -f "$NODES" >/dev/null || break; sleep 0.5; done
    for g in "${groups[@]}"; do kill -KILL -- "-$g" 2>/dev/null || true; done
    if pgrep -f "$NODES" >/dev/null; then
        echo "warning: processes still running after cleanup:" >&2
        pgrep -af "$NODES" >&2
    fi
    rm -rf "$DATA"
}
trap cleanup EXIT

params=()
setting="default params"
changed=()
default="$(ros2 pkg prefix --share face_attendance)/config/params.yaml"
cp "$default" "$DATA/params.yaml"
if [ -n "$IDENTITY_REUSE_S" ]; then
    if ! grep -q 'identity_reuse_s:' "$default"; then
        echo "This commit has no identity_reuse_s parameter; run it without IDENTITY_REUSE_S." >&2
        exit 1
    fi
    sed -i "s/identity_reuse_s: *[0-9.]*/identity_reuse_s: $IDENTITY_REUSE_S/" "$DATA/params.yaml"
    changed+=("identity_reuse_s $IDENTITY_REUSE_S")
fi
if [ -n "$DETECTOR_INPUT" ]; then
    if ! grep -q 'detector_input:' "$default"; then
        echo "This commit has no detector_input parameter; run it without DETECTOR_INPUT." >&2
        exit 1
    fi
    sed -i "s/detector_input: *\"[a-z_]*\"/detector_input: \"$DETECTOR_INPUT\"/" "$DATA/params.yaml"
    changed+=("detector_input $DETECTOR_INPUT")
fi
if [ ${#changed[@]} -gt 0 ]; then
    params=(params_file:="$DATA/params.yaml")
    setting="default params except $(IFS=,; echo "${changed[*]}" | sed 's/,/, /g')"
fi
mkdir -p "$DATA/faces"
if [ -n "$FACES" ]; then cp "$FACES"/*.npy "$DATA/faces/"; fi
setting="$setting, $(find "$DATA/faces" -name '*.npy' | wc -l) face(s) enrolled"

setsid ros2 launch face_attendance attendance.launch.py camera:=false view:=false data_dir:="$DATA" \
    ${params[@]+"${params[@]}"} >"$LOG" 2>&1 &
groups+=($!)

ready=0
for _ in $(seq 1 180); do
    if grep -q 'MiniFASNet models' "$LOG" && grep -q 'Listening on' "$LOG"; then ready=1; break; fi
    sleep 1
done
if [ "$ready" != 1 ]; then
    echo "Pipeline did not start within 180 s; see $LOG" >&2
    exit 1
fi

# What the running node really uses, not what was asked for.
reported=""
for _ in $(seq 1 10); do
    # "|| true": one slow answer must not end the script through set -e and pipefail
    reported="$(ros2 param get /face_attendance/face_recognition identity_reuse_s 2>/dev/null \
        | sed -n 's/^Double value is: *//p' || true)"
    [ -n "$reported" ] && break
    sleep 1
done
share="$(ros2 pkg prefix --share face_attendance)"
if [ -z "$reported" ] && ! grep -q 'identity_reuse_s' "$share/config/params.yaml"; then
    reported="none (this commit has no name reuse)"
fi
if [ -n "$IDENTITY_REUSE_S" ] && ! awk -v a="$reported" -v b="$IDENTITY_REUSE_S" \
        'BEGIN { exit !(a != "" && a + 0 == b + 0) }'; then
    echo "identity_reuse_s $IDENTITY_REUSE_S was asked for, but the node reports \"${reported:-nothing}\"." >&2
    echo "Stopping: this run would not measure what its name says." >&2
    exit 1
fi

detector_reported=""
for _ in $(seq 1 10); do
    detector_reported="$(ros2 param get /face_attendance/face_recognition detector_input 2>/dev/null \
        | sed -n 's/^String value is: *//p' || true)"
    [ -n "$detector_reported" ] && break
    sleep 1
done
if [ -z "$detector_reported" ] && ! grep -q 'detector_input' "$share/config/params.yaml"; then
    detector_reported="none (this commit always shrinks the input)"
fi
if [ -n "$DETECTOR_INPUT" ] && [ "$detector_reported" != "$DETECTOR_INPUT" ]; then
    echo "detector_input $DETECTOR_INPUT was asked for, but the node reports \"${detector_reported:-nothing}\"." >&2
    echo "Stopping: this run would not measure what its name says." >&2
    exit 1
fi

if [ "$RATE" = bag ]; then
    feed="ros2 bag play --loop, recorded speed"
    offered=()
else
    feed="paced_play.py, $RATE Hz, looped"
    offered=(--offered-log "${OUT}_offered.csv")
fi
note="bag $BAG (/camera/image_raw, $feed), attendance.launch.py camera:=false view:=false, $setting"
python3 "$HERE/latency_bench.py" "$OUT" --warmup "$WARMUP" --duration "$DURATION" \
    --note "$note" --node-setting "identity_reuse_s ${reported:-unknown}, detector_input ${detector_reported:-unknown}" \
    ${offered[@]+"${offered[@]}"} ${PIPELINE_COMMIT:+--pipeline-commit "$PIPELINE_COMMIT"} &
bench=$!
sleep 2
if [ "$RATE" = bag ]; then
    # A small read-ahead queue: the default 1000 images (about 0.9 GB) pushes a 7 GB machine into swap.
    setsid ros2 bag play "$BAG" --topics /camera/image_raw --loop --read-ahead-queue-size 30 \
        >"${OUT}_play.log" 2>&1 &
else
    setsid python3 "$HERE/paced_play.py" "$BAG" --rate "$RATE" --log "${OUT}_offered.csv" >"${OUT}_play.log" 2>&1 &
fi
groups+=($!)
wait "$bench"
