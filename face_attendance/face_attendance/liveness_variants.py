"""Liveness variants for offline experiments (E16 to E18, docs/decisions.md D18). The nodes do not use them.

A variant changes only what goes into the two MiniFASNet models (the box, the brightness of the crop) or how their
scores are combined over several boxes. `base` follows `LivenessClassifier.score_models` step by step, so it must
reproduce the stored liveness of a run exactly; that is the check that the tool itself is right.

All values are fixed in D18 (2026-12-15), before any run, and are not tuned.
"""
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

from .detector import Box
from .liveness import REAL_CLASS, expanded_crop_box, to_model_frame

BOX_SCALES = (0.85, 0.92, 1.08, 1.15)   # E16
TTA_SCALES = (0.92, 1.0, 1.08)          # E17
DARK_MEAN = 80.0                        # E18: a crop region darker than this (mean grey, 0 to 255) is brightened
TARGET_MEAN = 110.0                     # E18: gamma_dark brings the mean grey to this
CLAHE_CLIP = 2.0
CLAHE_TILES = (8, 8)


@dataclass(frozen=True)
class Variant:
    name: str
    box_scales: Tuple[float, ...] = (1.0,)
    brighten: Optional[str] = None      # None, 'gamma' or 'clahe'


def names() -> List[str]:
    return (['base'] + [f'box{s:g}' for s in BOX_SCALES] + ['tta3', 'gamma_dark', 'clahe_dark'])


def parse(name: str) -> Variant:
    if name == 'base':
        return Variant(name)
    if name == 'tta3':
        return Variant(name, TTA_SCALES)
    if name == 'gamma_dark':
        return Variant(name, brighten='gamma')
    if name == 'clahe_dark':
        return Variant(name, brighten='clahe')
    if name.startswith('box'):
        try:
            s = float(name[3:])
        except ValueError:
            s = 0.0
        if s in BOX_SCALES:
            return Variant(name, (s,))
    raise ValueError(f'unknown liveness variant {name!r}; known: {", ".join(names())}')


def scale_box(box: Box, s: float, src_w: int, src_h: int) -> Box:
    """The box scaled by `s` about its centre, moved (not cut) to stay inside the image. s = 1 returns the box."""
    if s == 1.0:
        return box
    w = min(src_w, max(1, int(round(box.w * s))))
    h = min(src_h, max(1, int(round(box.h * s))))
    cx, cy = box.x + box.w / 2, box.y + box.h / 2
    x = min(max(int(round(cx - w / 2)), 0), src_w - w)
    y = min(max(int(round(cy - h / 2)), 0), src_h - h)
    return Box(x, y, w, h, box.score)


def mean_grey(region: np.ndarray) -> float:
    return float(cv2.cvtColor(region, cv2.COLOR_BGR2GRAY).mean())


def _gamma_for_mean(grey: np.ndarray, target: float) -> float:
    """The gamma (below 1 brightens) that brings the mean of `grey` to `target`, found by bisection."""
    hist = np.bincount(grey.ravel(), minlength=256).astype(np.float64)
    levels = np.arange(256) / 255.0
    lo, hi = 0.02, 1.0
    for _ in range(40):
        g = (lo + hi) / 2
        mean = (hist * 255.0 * levels ** g).sum() / hist.sum()
        if mean < target:
            hi = g
        else:
            lo = g
    return (lo + hi) / 2


def brighten(region: np.ndarray, mode: Optional[str]) -> np.ndarray:
    """A dark crop region brightened with `mode`; brighter regions (and mode None) come back unchanged."""
    if mode is None or region.size == 0 or mean_grey(region) >= DARK_MEAN:
        return region
    if mode == 'gamma':
        g = _gamma_for_mean(cv2.cvtColor(region, cv2.COLOR_BGR2GRAY), TARGET_MEAN)
        lut = np.clip(255.0 * (np.arange(256) / 255.0) ** g + 0.5, 0, 255).astype(np.uint8)
        return cv2.LUT(region, lut)
    if mode == 'clahe':
        lab = cv2.cvtColor(region, cv2.COLOR_BGR2LAB)
        clahe = cv2.createCLAHE(clipLimit=CLAHE_CLIP, tileGridSize=CLAHE_TILES)
        lab[:, :, 0] = clahe.apply(np.ascontiguousarray(lab[:, :, 0]))
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    raise ValueError(f'unknown brighten mode {mode!r}')


class VariantScorer:
    """Scores faces like `LivenessClassifier.score_models`, with a variant's box scale and brightening."""

    def __init__(self, classifier):
        self.classifier = classifier

    def score_models(self, bgr: np.ndarray, boxes: Sequence[Box], box_scale: float = 1.0,
                     mode: Optional[str] = None) -> Tuple[np.ndarray, np.ndarray]:
        """Class probabilities (models, faces, 3) and the mean grey of every crop region before brightening
        (models, faces)."""
        c = self.classifier
        probs = np.zeros((len(c.models), len(boxes), 3), dtype=np.float64)
        greys = np.zeros((len(c.models), len(boxes)), dtype=np.float64)
        if not boxes:
            return probs, greys
        src_h, src_w = bgr.shape[:2]
        frame, sboxes = to_model_frame(bgr, [scale_box(b, box_scale, src_w, src_h) for b in boxes])
        fh, fw = frame.shape[:2]
        torch = c._torch
        with torch.no_grad():
            for m, (model, h, w, scale) in enumerate(c.models):
                crops = []
                for k, b in enumerate(sboxes):
                    if scale is None:
                        region = frame
                    else:
                        left, top, right, bottom = expanded_crop_box(fw, fh, b, scale)
                        region = frame[top:bottom + 1, left:right + 1]
                    greys[m, k] = mean_grey(region)
                    crops.append(cv2.resize(brighten(region, mode), (w, h)))
                batch = torch.from_numpy(np.stack([x.transpose(2, 0, 1) for x in crops])).float().to(c.device)
                probs[m] = c._softmax(model(batch), dim=1).cpu().numpy()
        return probs, greys

    def score_variant(self, bgr: np.ndarray, boxes: Sequence[Box], variant: Variant) -> Tuple[np.ndarray, np.ndarray]:
        """Probabilities averaged over the variant's box scales, and the crop greys at scale 1 (or the first)."""
        runs = [self.score_models(bgr, boxes, s, variant.brighten) for s in variant.box_scales]
        probs = np.mean([p for p, _ in runs], axis=0)
        return probs, runs[0][1]


def liveness(probs: np.ndarray) -> np.ndarray:
    """The node's liveness per face: the mean of the models' "real" probability."""
    return probs[:, :, REAL_CLASS].mean(axis=0)


def read_rows(results_csv: str) -> Tuple[dict, List[dict]]:
    """Header and rows of a results CSV, values kept as text so copied rows stay byte for byte the same."""
    import csv
    header, lines = {}, []
    with open(results_csv, newline='') as f:
        for line in f:
            if line.startswith('#'):
                key, _, value = line[1:].partition(':')
                header[key.strip()] = value.strip()
            else:
                lines.append(line)
    return header, list(csv.DictReader(lines))


def rescore(frames, rows: Sequence[dict], scorer: VariantScorer, variants: Sequence[Variant], face_stride: int = 1,
            clock=None):
    """Recompute the liveness of stored rows with every variant, decoding each frame once.

    frames: (index, t, bgr) in order. rows: stored result rows (text). Every `face_stride`-th face row is scored
    (1: all; with more, the output is for tables only, not for the vote). Rows without a face are kept.
    Returns {variant name: (result rows, model rows, seconds spent in the models, faces scored)}.
    """
    import time
    clock = clock or time.perf_counter
    by_frame, order, n = {}, [], 0
    for r in rows:
        f = int(r['frame'])
        if f not in by_frame:
            by_frame[f] = []
            order.append(f)
        if int(r['face']) < 0:
            by_frame[f].append((r, False))
        else:
            by_frame[f].append((r, n % face_stride == 0))
            n += 1
    out = {v.name: ([], [], 0.0, 0) for v in variants}
    wanted = set(order)
    for index, _, bgr in frames:
        if index not in wanted:
            continue
        entries = by_frame[index]
        picked = [r for r, keep in entries if keep]
        boxes = [Box(int(r['x']), int(r['y']), int(r['w']), int(r['h']), float(r['det_score'])) for r in picked]
        for v in variants:
            res, mod, secs, count = out[v.name]
            if boxes:
                t0 = clock()
                probs, greys = scorer.score_variant(bgr, boxes, v)
                secs += clock() - t0
                count += len(boxes)
                live = liveness(probs)
            k = 0
            for r, keep in entries:
                if int(r['face']) < 0:
                    res.append(dict(r))
                elif keep:
                    res.append(dict(r, liveness=f'{live[k]:.6f}'))
                    m = {key: r[key] for key in ('frame', 't_s', 'face', 'x', 'y', 'w', 'h', 'det_score')}
                    m['liveness'] = f'{live[k]:.6f}'
                    for j, name in enumerate(scorer.classifier.names):
                        for c, cls in enumerate(('print', 'real', 'replay')):
                            m[f'{name}:{cls}'] = f'{probs[j, k, c]:.6f}'
                        m[f'{name}:grey'] = f'{greys[j, k]:.1f}'
                    mod.append(m)
                    k += 1
            out[v.name] = (res, mod, secs, count)
    return out


def write_csv(path: str, header: dict, fields: Sequence[str], rows: Sequence[dict]) -> None:
    """Write through a temporary file, so an interrupted run leaves no half file behind."""
    import csv
    import os
    tmp = path + '.part'
    with open(tmp, 'w', newline='') as f:
        for key, value in header.items():
            f.write(f'# {key}: {value}\n')
        w = csv.DictWriter(f, fieldnames=list(fields), extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)
