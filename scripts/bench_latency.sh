#!/usr/bin/env bash
# Measure pipeline latency of any commit on the recorded bag, N times (run on HOST).
#
#   scripts/bench_latency.sh <commit> <name> [runs=3]
#   scripts/bench_latency.sh 07232f2 base 3        # M1 start commit, 3 runs
#
# Builds the package from `git archive <commit>` in a throwaway fa-dev container (same --net=host
# --ipc=host as scripts/dev_container.sh, own ROS_DOMAIN_ID), and runs scripts/run_latency.sh from THIS
# checkout once per run (30 s warm-up, 60 s measured; WARMUP and DURATION change that). Results go to
# $OUT_DIR (default ~/clips/latency): <name>_<commit>_<i>_summary.txt, _events.csv, _launch.log.
# The bag is fed at a fixed RATE (default 10 images per second; RATE=bag: recorded speed, as before 2026-12-14).
# Compare only runs with the same RATE, made in the same desktop session.
# The faces in FACES_DIR (default ~/fa_data/faces, mounted read-only) are copied into the throwaway data folder.
# IDENTITY_REUSE_S=0.75 switches name reuse on, for commits that have it.
# Takes about 2 minutes per run plus the build. Needs a quiet machine: close the browser, nothing else
# running (scripts/check_clean.sh).
set -euo pipefail

if [ $# -lt 2 ]; then
    sed -n '2,16p' "$0"
    exit 2
fi
COMMIT="$(git -C "$(dirname "$0")/.." rev-parse --short "$1")"
NAME="$2"
RUNS="${3:-3}"
WARMUP="${WARMUP:-30}"
DURATION="${DURATION:-60}"
RATE="${RATE:-10}"
FACES_DIR="${FACES_DIR:-$HOME/fa_data/faces}"
IDENTITY_REUSE_S="${IDENTITY_REUSE_S:-}"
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
    -e FACES=/faces -e IDENTITY_REUSE_S="$IDENTITY_REUSE_S" -v "$FACES_DIR":/faces:ro \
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
    sed -n '/^note/p;/^machine/p;/^publishers/p;/^WARNING/p;/^messages/p;/^offered/p;/^processed/p;/with a face/p' "$f"
done
