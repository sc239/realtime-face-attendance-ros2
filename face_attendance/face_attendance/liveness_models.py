"""What each anti-spoofing model says on its own, and what it looks at (eval_clip liveness).

Only detection and liveness run (no embeddings), so a 60 s clip takes about a minute. Per face it writes the
three class probabilities of every model and the crop scale really used, and it can draw a contact sheet of the
exact model inputs.
"""
import csv
import statistics
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from . import evaluation as ev
from .liveness import effective_scale, REAL_CLASS, to_model_frame

CLASSES = ('print', 'real', 'replay')    # order of the MiniFASNet outputs
BASE_FIELDS = ['frame', 't_s', 'face', 'x', 'y', 'w', 'h', 'det_score', 'liveness']
TILE = 160
LABEL = 34


def fields(model_names: Sequence[str]) -> List[str]:
    out = list(BASE_FIELDS)
    for name in model_names:
        out += [f'{name}:{c}' for c in CLASSES] + [f'{name}:scale']
    return out


def run(frames: Iterable[Tuple[int, float, np.ndarray]], detector, classifier, path: str,
        header: Dict[str, str], progress=None) -> int:
    """Write one row per face (face -1: none). Returns the number of frames."""
    n = 0
    with open(path, 'w', newline='') as f:
        for key, value in header.items():
            f.write(f'# {key}: {value}\n')
        out = csv.writer(f)
        names = classifier.names
        out.writerow(fields(names))
        for index, t, bgr in frames:
            boxes = detector.detect(bgr)
            if not boxes:
                out.writerow([index, f'{t:.4f}', -1] + [''] * (len(fields(names)) - 3))
            else:
                probs = classifier.score_models(bgr, boxes)
                small, scaled = to_model_frame(bgr, boxes)
                for k, (b, sb) in enumerate(zip(boxes, scaled)):
                    row = [index, f'{t:.4f}', k, b.x, b.y, b.w, b.h, f'{b.score:.6f}',
                           f'{probs[:, k, REAL_CLASS].mean():.6f}']
                    for m, (_, _, _, scale) in enumerate(classifier.models):
                        used = effective_scale(small.shape[1], small.shape[0], sb, scale) if scale else 0.0
                        row += [f'{p:.6f}' for p in probs[m, k]] + [f'{used:.2f}']
                    out.writerow(row)
            n += 1
            if progress:
                progress(n, index, t)
    return n


def read(path: str) -> Tuple[List[str], List[dict]]:
    """(model names, rows with a face); numbers are converted."""
    with open(path, newline='') as f:
        rows = [r for r in csv.DictReader(line for line in f if not line.startswith('#'))]
    names = [k[:-len(':real')] for k in (rows[0] if rows else {}) if k.endswith(':real')]
    return names, [{k: float(v) for k, v in r.items()} for r in rows if int(r['face']) >= 0]


def format_models(name: str, names: Sequence[str], rows: Sequence[dict], s: ev.Settings) -> str:
    """Live share and median per model and face width, and the most likely class per model."""
    rows = [r for r in rows if r['det_score'] >= s.detector_confidence]
    cols = [('both (mean)', 'liveness')] + [(n, f'{n}:real') for n in names]
    lines = [f'{name}: {len(rows)} faces at detector confidence {s.detector_confidence} or more; per column: '
             f'faces with a real score of {s.liveness_threshold} or more (median)',
             ' | '.join([f'{"face width px":>13}', 'faces', *(f'{c:>24}' for c, _ in cols),
                         *(f'{n + " crop":>12}' for n in names)])]
    for lo, hi in ev.WIDTH_BINS + [(0, 10000)]:
        part = [r for r in rows if lo <= r['w'] < hi]
        if not part:
            continue
        label = 'all' if (lo, hi) == (0, 10000) else ev.bin_label(lo, hi)
        cells = []
        for _, key in cols:
            live = sum(r[key] >= s.liveness_threshold for r in part)
            median = statistics.median(r[key] for r in part)
            cells.append(f'{live:5d} ({100.0 * live / len(part):5.1f} %) ({median:.3f})')
        crops = [f'{statistics.median(r[f"{n}:scale"] for r in part):12.2f}' for n in names]
        lines.append(' | '.join([f'{label:>13}', f'{len(part):5d}'] + [f'{c:>24}' for c in cells] + crops))
    for n in names:
        top = [max(CLASSES, key=lambda c: r[f'{n}:{c}']) for r in rows]
        lines.append(f'most likely class, {n}: ' + ', '.join(f'{c} {top.count(c)}' for c in CLASSES))
    return '\n'.join(lines)


def pick(rows: Sequence[dict], count: int, s: ev.Settings) -> List[dict]:
    """`count` faces in time order: half judged live, half judged spoof, each half spread over its frames."""
    rows = [r for r in rows if r['det_score'] >= s.detector_confidence]
    live = [r for r in rows if r['liveness'] >= s.liveness_threshold]
    spoof = [r for r in rows if r['liveness'] < s.liveness_threshold]
    n_live = min(len(live), max(count // 2, count - len(spoof)))
    n_spoof = min(len(spoof), count - n_live)
    out = []
    for group, n in ((live, n_live), (spoof, n_spoof)):
        out += [group[int((i + 0.5) * len(group) / n)] for i in range(n)]
    return sorted(out, key=lambda r: (r['frame'], r['face']))


def contact_sheet(images: Iterable[Tuple[int, float, np.ndarray]], chosen: Sequence[dict], names: Sequence[str],
                  crops_of: Callable, s: ev.Settings, per_row: int = 5) -> Optional[np.ndarray]:
    """One cell per chosen face: the input of every model side by side, with the scores above it."""
    from .detector import Box
    wanted: Dict[int, List[dict]] = {}
    for r in chosen:
        wanted.setdefault(int(r['frame']), []).append(r)
    cells = []
    for index, _, bgr in images:
        for r in wanted.get(index, []):
            box = Box(int(r['x']), int(r['y']), int(r['w']), int(r['h']), r['det_score'])
            tiles = [cv2.resize(c[0], (TILE, TILE), interpolation=cv2.INTER_NEAREST) for c in crops_of(bgr, [box])]
            live = r['liveness'] >= s.liveness_threshold
            bar = np.zeros((LABEL, TILE * len(tiles), 3), np.uint8)
            bar[:] = (0, 90, 0) if live else (0, 0, 130)
            text = f'{r["t_s"]:.1f} s  w {int(r["w"])}  {"LIVE" if live else "SPOOF"} {r["liveness"]:.2f}'
            cv2.putText(bar, text, (4, 13), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
            for m, n in enumerate(names):
                cv2.putText(bar, f'{n}: {r[f"{n}:real"]:.2f}', (4 + m * TILE, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.42,
                            (255, 255, 255), 1, cv2.LINE_AA)
            cells.append(cv2.copyMakeBorder(np.vstack([bar, np.hstack(tiles)]), 0, 6, 0, 6, cv2.BORDER_CONSTANT))
    if not cells:
        return None
    while len(cells) % per_row:
        cells.append(np.zeros_like(cells[0]))
    return np.vstack([np.hstack(cells[i:i + per_row]) for i in range(0, len(cells), per_row)])
