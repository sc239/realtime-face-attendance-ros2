"""Image conditions around the faces of an eval_clip run: brightness, contrast, saturation, colour, motion.

Second pass over a recording with the boxes already in its results CSV, so no models are run. It helps to
find out why one clip gets worse liveness or detection results than another with the same person.
"""
import csv
import statistics
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from . import evaluation as ev

SATURATED = 250         # grey level from which a pixel counts as blown out
CARRY_S = 1.0           # a frame without any detection uses the last box, at most this old
MOTION_WINDOW_S = 0.2   # motion is measured over this time, so 1 px of box jitter does not dominate

IMAGE_FIELDS = ['frame', 'face', 'carried', 'luma', 'frame_luma', 'contrast', 'saturated', 'red_blue']

# Bins per measure for the pooled tables.
BINS = {
    'luma': [0, 40, 60, 80, 100, 130, 256],
    'luma/frame': [0, 0.4, 0.6, 0.8, 1.0, 1.3, 100],
    'contrast': [0, 15, 20, 25, 30, 40, 256],
    'saturated %': [0, 0.01, 0.5, 2, 5, 101],
    'red/blue': [0, 1.0, 1.2, 1.4, 1.6, 2.0, 100],
    'motion': [0, 0.05, 0.1, 0.2, 0.5, 1000],
}


def measure(bgr: np.ndarray, box: Tuple[int, int, int, int]) -> Optional[Dict[str, float]]:
    """Stats of one face box (x, y, w, h), clipped to the image. None if nothing of it is inside."""
    x, y, w, h = box
    x0, y0 = max(x, 0), max(y, 0)
    crop = bgr[y0:max(y + h, 0), x0:max(x + w, 0)]
    if crop.size == 0:
        return None
    grey = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    blue, _, red = crop.reshape(-1, 3).mean(axis=0)
    return {
        'luma': float(grey.mean()),
        'contrast': float(grey.std()),
        'saturated': float((grey >= SATURATED).mean()),
        'red_blue': float(red / max(blue, 1.0)),
    }


def write_stats(images: Iterable[Tuple[int, float, np.ndarray]], frames: Sequence[ev.Frame], path: str) -> int:
    """Write one row per face, and one (face -1) per frame that only has a carried box. Returns the rows.

    Raises ValueError if the images do not cover the frames of the CSV (wrong input file).
    """
    by_index = {fr.index: fr for fr in frames}
    seen, rows, last, last_t = 0, 0, None, None
    with open(path, 'w', newline='') as f:
        out = csv.writer(f)
        out.writerow(IMAGE_FIELDS)
        for index, t, bgr in images:
            fr = by_index.get(index)
            if fr is None:
                continue
            seen += 1
            boxes = [(k, 0, (face.x, face.y, face.w, face.h)) for k, face in enumerate(fr.faces)]
            if boxes:
                best = max(fr.faces, key=lambda face: face.det_score)
                last, last_t = (best.x, best.y, best.w, best.h), t
            elif last is not None and t - last_t <= CARRY_S:
                boxes = [(-1, 1, last)]
            frame_luma = float(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).mean()) if boxes else 0.0
            for k, carried, box in boxes:
                m = measure(bgr, box)
                if m is None:
                    continue
                out.writerow([index, k, carried, f'{m["luma"]:.2f}', f'{frame_luma:.2f}', f'{m["contrast"]:.2f}',
                              f'{m["saturated"]:.5f}', f'{m["red_blue"]:.3f}'])
                rows += 1
    if seen != len(by_index):
        raise ValueError(f'the input has {seen} of the {len(by_index)} frames in the CSV: is it the same recording?')
    return rows


def motion(frames: Sequence[ev.Frame], window_s: float = MOTION_WINDOW_S) -> Dict[int, float]:
    """Speed of the box centre in face widths per second, per frame index.

    Compares each frame with the newest one at least window_s older. Frames without a detection at either
    end, or with the older one more than 2 windows away, are left out.
    """
    out: Dict[int, float] = {}
    j = 0
    for fr in frames:
        while j + 1 < len(frames) and frames[j + 1].t <= fr.t - window_s + 1e-3:
            j += 1
        old = frames[j]
        dt = fr.t - old.t
        if not (window_s - 1e-3 <= dt <= 2 * window_s) or not fr.faces or not old.faces:
            continue
        a = max(old.faces, key=lambda face: face.det_score)
        b = max(fr.faces, key=lambda face: face.det_score)
        shift = np.hypot(b.x + b.w / 2 - a.x - a.w / 2, b.y + b.h / 2 - a.y - a.h / 2)
        out[fr.index] = float(shift / ((a.w + b.w) / 2) / dt)
    return out


@dataclass
class Sample:
    """One frame: what it looked like and what the pipeline made of it (the best face only)."""
    values: Dict[str, float]
    liveness: Optional[float]   # None: no face at detector_confidence
    width: int                  # 0: carried box


def read_samples(frames: Sequence[ev.Frame], path: str, s: ev.Settings) -> List[Sample]:
    """Join the image CSV with the frames. Frames without a usable box are left out."""
    rows: Dict[Tuple[int, int], Dict[str, str]] = {}
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            rows[(int(row['frame']), int(row['face']))] = row
    speed = motion(frames)
    samples = []
    for fr in frames:
        k = max(range(len(fr.faces)), key=lambda i: fr.faces[i].det_score) if fr.faces else -1
        row = rows.get((fr.index, k))
        if row is None:
            continue
        luma, frame_luma = float(row['luma']), float(row['frame_luma'])
        values = {'luma': luma, 'luma/frame': luma / max(frame_luma, 1.0), 'contrast': float(row['contrast']),
                  'saturated %': 100.0 * float(row['saturated']), 'red/blue': float(row['red_blue'])}
        if fr.index in speed:
            values['motion'] = speed[fr.index]
        face = fr.faces[k] if k >= 0 else None
        is_kept = face is not None and face.det_score >= s.detector_confidence
        samples.append(Sample(values, face.liveness if is_kept else None, face.w if face else 0))
    return samples


def _outcome(samples: Sequence[Sample], s: ev.Settings) -> str:
    live = [x.liveness for x in samples if x.liveness is not None]
    empty = len(samples) - len(live)
    text = f'{len(samples):6d} | {empty:5d} ({100.0 * empty / len(samples):5.1f} %)'
    if not live:
        return f'{text} | {"-":>21} | {"-":>8}'
    n = sum(v >= s.liveness_threshold for v in live)
    return f'{text} | {n:5d} of {len(live):5d} ({100.0 * n / len(live):3.0f} %) | {statistics.median(live):8.3f}'


OUTCOME_HEADER = 'frames | no face         | judged live           | liveness'


def format_conditions(clips: Sequence[Tuple[str, Sequence[Sample]]], s: ev.Settings, pooled: bool = True) -> str:
    """A table with the medians of every clip, then one pooled table per measure."""
    names = list(BINS)
    size = max([len(name) for name, _ in clips] + [4])
    lines = ['Medians per clip, over frames with a box (a carried box counts as no face). '
             'motion: face widths per second.',
             f'{"clip":{size}} | {OUTCOME_HEADER} | width | ' + ' | '.join(f'{n:>11}' for n in names)]
    for name, samples in clips:
        if not samples:
            lines.append(f'{name:{size}} | no frames with a box')
            continue
        widths = [x.width for x in samples if x.width]
        cells = []
        for n in names:
            v = [x.values[n] for x in samples if n in x.values]
            cells.append(f'{statistics.median(v):11.2f}' if v else f'{"-":>11}')
        width = f'{statistics.median(widths):5.0f}' if widths else f'{"-":>5}'
        lines.append(f'{name:{size}} | {_outcome(samples, s)} | {width} | ' + ' | '.join(cells))
    if pooled:
        everything = [x for _, samples in clips for x in samples]
        for n in names:
            lines += ['', f'{n:>13} | {OUTCOME_HEADER}']
            for lo, hi in zip(BINS[n], BINS[n][1:]):
                part = [x for x in everything if n in x.values and lo <= x.values[n] < hi]
                if part:
                    lines.append(f'{f"{lo:g} to {hi:g}":>13} | {_outcome(part, s)}')
    return '\n'.join(lines)
