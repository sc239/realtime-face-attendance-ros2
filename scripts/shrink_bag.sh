#!/usr/bin/env bash
# Cut a time window out of a bag and compress it (mcap preset zstd_small), e.g. for a release asset.
# Run inside the dev container.
#
#   scripts/shrink_bag.sh /bags/m0_live_60s /bags/demo_15s 10 15     # seconds 10 to 25
#   scripts/shrink_bag.sh /bags/m0_live_60s /bags/m0_live_small      # whole bag, compressed
#
# Measured on the M0 bag: 15 s of 640x480 rgb8 at 30 fps is 404 MB raw, 118 MB with zstd_small.
set -euo pipefail

if [ $# -lt 2 ] || [ $# -gt 4 ]; then
    echo "usage: $0 <in-bag> <out-bag> [start-s] [duration-s]" >&2
    exit 1
fi
IN="$1"
OUT="$2"
START_S="${3:-}"
DURATION_S="${4:-}"

window=""
if [ -n "$START_S" ]; then
    bag_start=$(python3 -c "import sys, yaml; m = yaml.safe_load(open(sys.argv[1]))['rosbag2_bagfile_information']; \
print(m['starting_time']['nanoseconds_since_epoch'])" "$IN/metadata.yaml")
    from_ns=$(python3 -c "print(int($bag_start + float('$START_S') * 1e9))")
    window="  start_time_ns: $from_ns"
    if [ -n "$DURATION_S" ]; then
        to_ns=$(python3 -c "print(int($from_ns + float('$DURATION_S') * 1e9))")
        window="$window"$'\n'"  end_time_ns: $to_ns"
    fi
fi

options="$(mktemp --suffix=.yaml)"
trap 'rm -f "$options"' EXIT
cat > "$options" <<YAML
output_bags:
- uri: $OUT
  storage_id: mcap
  storage_preset_profile: zstd_small
  all_topics: true
$window
YAML

ros2 bag convert -i "$IN" -o "$options"
ros2 bag info "$OUT"
du -sh "$OUT"
