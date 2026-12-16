#!/usr/bin/env bash
# Fails if git tracks a file that could hold faces or private data: pictures, videos, bags,
# embeddings, face databases, or anything in a faces, clips or eval folder.
# Only the allowed files below pass. Run from anywhere inside the repository; CI runs it on every PR.
set -euo pipefail
cd "$(dirname "$0")/.."
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    list() { git ls-files; }
else  # a checkout without .git (CI without git): every file in the tree counts
    list() { find . -type f -not -path './.git/*' | sed 's|^\./||'; }
fi

ALLOWED='^(face_attendance/test/data/image_(F1|F2|T1)\.jpg|docs/media/demo_t1_f1_f2\.gif|docs/benchmarks/liveness_labels\.csv)$'
RISKY='\.(png|jpe?g|gif|bmp|webp|tiff?|mp4|mkv|avi|mov|webm|npz|npy|pkl|pickle|db|sqlite3?|db3|mcap|bag|csv)$|(^|/)(faces|clips|eval|fa_data)/'

hits=$(list | grep -i -E "$RISKY" | grep -v -E "$ALLOWED" || true)
if [ -n "$hits" ]; then
    echo "Tracked files that could hold faces or private data (remove them, or add them to ALLOWED after review):"
    echo "$hits"
    exit 1
fi
echo "No face or data files tracked (allowed: Minivision samples, demo GIF, liveness labels)."
