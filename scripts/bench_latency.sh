#!/usr/bin/env bash
# Measure pipeline latency of any commit on the recorded bag, N times (run on HOST).
#
#   scripts/bench_latency.sh <commit> <name> [runs=3] [identity_reuse_s]
#   scripts/bench_latency.sh 07232f2 base 3        # M1 start commit, 3 runs
#   scripts/bench_latency.sh d02af08 a3_on 3 0.75  # name reuse on (identity_reuse_s 0.75)
#
# Builds the package from `git archive <commit>` in a throwaway fa-dev container (same --net=host
# --ipc=host as scripts/dev_container.sh, own ROS_DOMAIN_ID), and runs scripts/run_latency.sh from THIS
# checkout once per run (30 s warm-up, 60 s measured; WARMUP and DURATION change that). Results go to
# $OUT_DIR (default ~/clips/latency): <name>_<commit>_<i>_summary.txt, _events.csv, _launch.log.
# The bag is fed at a fixed rate: BENCH_HZ (or RATE), default 10 images per second; RATE=bag: recorded speed, as
# before 2026-12-14. 10 Hz is more than the pipeline handles, so the p50 there is mostly queue wait; 3 Hz is not.
# Compare only runs with the same RATE, made in the same desktop session.
# The faces in FACES_DIR (default ~/fa_data/faces, mounted read-only) are copied into the throwaway data folder.
# identity_reuse_s: the 4th argument (or IDENTITY_REUSE_S=0.75 in the environment of THIS command). Each run checks
# what the running node reports and stops if it differs. A name containing "_on" needs a value above 0, a name
# containing "_off" must not have one, so a lost setting stops the benchmark instead of measuring the wrong thing.
# DETECTOR_INPUT=full (or small_then_full) in the environment of THIS command sets detector_input; checked the same way.
# Takes about 2 minutes per run plus the build. Needs a quiet machine: close the browser, nothing else
# running (scripts/check_clean.sh).
set -euo pipefail

if [ $# -lt 2 ]; then
    sed -n '2,21p' "$0"
    exit 2
fi
COMMIT="$(git -C "$(dirname "$0")/.." rev-parse --short "$1")"
NAME="$2"
RUNS="${3:-3}"
WARMUP="${WARMUP:-30}"
DURATION="${DURATION:-60}"
RATE="${BENCH_HZ:-${RATE:-10}}"
FACES_DIR="${FACES_DIR:-$HOME/fa_data/faces}"
IDENTITY_REUSE_S="${4:-${IDENTITY_REUSE_S:-}}"
if [ -n "$IDENTITY_REUSE_S" ]; then
    # The node declares a double: "0" in params.yaml would be an integer and stop the node at start.
    if ! IDENTITY_REUSE_S="$(python3 -c 'import sys; print(float(sys.argv[1]))' "$IDENTITY_REUSE_S" 2>/dev/null)"; then
        echo "identity_reuse_s must be a number of seconds, such as 0.75 or 0" >&2
        exit 1
    fi
fi
reuse_on=$(awk -v v="${IDENTITY_REUSE_S:-0}" 'BEGIN { print (v + 0 > 0) ? 1 : 0 }')
case "$NAME" in
    *_on*) if [ "$reuse_on" != 1 ]; then
               echo "The name \"$NAME\" says name reuse is on, but identity_reuse_s is not set above 0." >&2
               echo "Give it as the 4th argument: $0 $1 $NAME $RUNS 0.75" >&2
               exit 1
           fi ;;
    *_off*) if [ "$reuse_on" = 1 ]; then
                echo "The name \"$NAME\" says name reuse is off, but identity_reuse_s is $IDENTITY_REUSE_S." >&2
                exit 1
            fi ;;
esac
DETECTOR_INPUT="${DETECTOR_INPUT:-}"
case "$DETECTOR_INPUT" in
    ""|small|full|small_then_full) ;;
    *) echo "DETECTOR_INPUT must be small, full or small_then_full" >&2; exit 1 ;;
esac
echo "commit $COMMIT, name $NAME, $RUNS run(s), $RATE Hz, identity_reuse_s ${IDENTITY_REUSE_S:-from the commit defaults}, detector_input ${DETECTOR_INPUT:-from the commit defaults}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BAG_DIR="${BAG_DIR:-$HOME/bags}"
BAG="${BAG:-m0_live_60s}"
OUT_DIR="${OUT_DIR:-$HOME/clips/latency}"
mkdir -p "$OUT_DIR"

if [ -n "$(docker ps -aq --filter 'name=^/?fa_bench$')" ]; then
    echo "A container named fa_bench exists: another benchmark is running, or one was interrupted." >&2
    echo "If nothing is running: docker rm -f fa_bench" >&2
    exit 1
fi
if ! ls "$FACES_DIR"/*.npy >/dev/null 2>&1; then
    echo "No enrolled face in $FACES_DIR (set FACES_DIR): every face would be \"unknown\"." >&2
    exit 1
fi
"$REPO/scripts/check_clean.sh"

SRC="$(mktemp -d /tmp/fa_bench_src.XXXXXX)"
trap 'rm -rf "$SRC"' EXIT
git -C "$REPO" archive "$COMMIT" | tar -x -C "$SRC"

docker run --rm --name fa_bench --net=host --ipc=host -e ROS_DOMAIN_ID=83 -e RATE="$RATE" \
    -e FACES=/faces -e IDENTITY_REUSE_S="$IDENTITY_REUSE_S" -e DETECTOR_INPUT="$DETECTOR_INPUT" -v "$FACES_DIR":/faces:ro \
    -v "$SRC":/src:ro -v "$REPO":/tools:ro -v "$BAG_DIR":/bags:ro -v "$OUT_DIR":/out \
    fa-dev bash -c "
set -e
source /opt/ros/jazzy/setup.bash
mkdir -p /ws/src && cp -r /src /ws/src/repo && cd /ws
MAKEFLAGS=-j2 colcon build --symlink-install --parallel-workers 2 > /out/${NAME}_${COMMIT}_build.log 2>&1
source install/setup.bash
for i in \$(seq 1 $RUNS); do
    PIPELINE_COMMIT=$COMMIT /tools/scripts/run_latency.sh /bags/$BAG /out/${NAME}_${COMMIT}_\$i $WARMUP $DURATION \
        > /out/${NAME}_${COMMIT}_\$i.out 2>&1 && echo \"run \$i done\" || echo \"run \$i FAILED, see ${NAME}_${COMMIT}_\$i.out\"
    sleep 10
done
chown -R $(id -u):$(id -g) /out
"

for i in $(seq 1 "$RUNS"); do
    f="$OUT_DIR/${NAME}_${COMMIT}_${i}_summary.txt"
    [ -f "$f" ] || continue
    echo "=== $f"
    sed -n '/^note/p;/^node/p;/^reuse/p;/^machine/p;/^publishers/p;/^WARNING/p' "$f"
    sed -n '/^messages/p;/^offered/p;/^processed/p;/with a face/p' "$f"
done
