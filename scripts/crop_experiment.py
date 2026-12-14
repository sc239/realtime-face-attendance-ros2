#!/usr/bin/env python3
"""Does another crop for the two liveness models separate real faces from the full-frame screen? (fix list E12)

Run inside the dev container, after `eval_clip run` and `eval_clip liveness` for every clip of the labels file:

    python3 scripts/crop_experiment.py score docs/benchmarks/liveness_labels.csv /clips/eval /clips /clips/crop_exp
    python3 scripts/crop_experiment.py table docs/benchmarks/liveness_labels.csv /clips/eval /clips/crop_exp
    python3 scripts/crop_experiment.py search docs/benchmarks/liveness_labels.csv /clips/eval /clips/crop_exp

`score` runs both models on every crop variant of every face (1 to 2 minutes per clip). `table` prints the share
judged live per variant. `search` tries every variant, model weight, threshold and vote mean against the acceptance
rule of `eval_clip sweep`. Only for experiments: the nodes use the variant `base`.
"""
import argparse
import dataclasses
import itertools
import os

import cv2
import numpy as np

from face_attendance import evaluation as ev
from face_attendance import liveness_models
from face_attendance import liveness_sweep as ls
from face_attendance.detector import Box
from face_attendance.liveness import expanded_crop_box, LivenessClassifier, REAL_CLASS, to_model_frame

VARIANTS = ['base', 'pad_replicate', 'pad_black', 'tight_1.5', 'area', 'no_squash']
SIZE = (80, 80)
RATES = (3.0, 10.0, 0.0)


def shrunk(frame, box, scale, interpolation=cv2.INTER_LINEAR):
    """The crop of the node (and of the original project): shrunk to fit into the image."""
    left, top, right, bottom = expanded_crop_box(frame.shape[1], frame.shape[0], box, scale)
    return cv2.resize(frame[top:bottom + 1, left:right + 1], SIZE, interpolation=interpolation)


def padded(frame, box, scale, border):
    """The full crop, with the part outside the image filled in."""
    h, w = frame.shape[:2]
    (cx, cy), half_w, half_h = box.center, box.w * scale / 2, box.h * scale / 2
    left, top = int(round(cx - half_w)), int(round(cy - half_h))
    right, bottom = int(round(cx + half_w)), int(round(cy + half_h))
    p = max(0, -left, -top, right - w, bottom - h) + 1
    big = cv2.copyMakeBorder(frame, p, p, p, p, border)
    return cv2.resize(big[top + p:bottom + p, left + p:right + p], SIZE)


def crop_variants(bgr, box, scale):
    frame, (small,) = to_model_frame(bgr, [box])
    return [shrunk(frame, small, scale),
            padded(frame, small, scale, cv2.BORDER_REPLICATE),
            padded(frame, small, scale, cv2.BORDER_CONSTANT),
            shrunk(frame, small, 1.5),
            shrunk(frame, small, scale, cv2.INTER_AREA),
            shrunk(bgr, box, scale)]


def score(labels, eval_dir, clip_dir, out_dir):
    """Write <out_dir>/<run>.npz: the real score per face, variant and model."""
    import torch
    here = os.path.dirname(os.path.realpath(__file__))
    models = LivenessClassifier(os.path.join(here, '..', 'face_attendance', 'models', 'anti_spoof')).models
    os.makedirs(out_dir, exist_ok=True)
    for lab in labels:
        base = os.path.join(eval_dir, lab.run)
        header, _ = ev.read_results(base + '.csv')
        _, rows = liveness_models.read(base + '_models.csv')
        video = os.path.join(clip_dir, lab.run + '.mkv')
        if not os.path.exists(video):                   # the sweep runs are called lossless, dim, ...
            video = os.path.join(clip_dir, os.path.basename(header['input']))
        by_frame = {}
        for i, r in enumerate(rows):
            by_frame.setdefault(int(r['frame']), []).append(i)
        real = np.zeros((len(rows), len(VARIANTS), len(models)), np.float32)
        with torch.no_grad():
            for index, _, bgr in ev.iter_frames(video):
                for i in by_frame.get(index, []):
                    box = Box(*(int(rows[i][k]) for k in 'xywh'))
                    for m, (model, _, _, scale) in enumerate(models):
                        batch = np.stack([c.transpose(2, 0, 1) for c in crop_variants(bgr, box, scale)])
                        out = torch.softmax(model(torch.from_numpy(batch).float()), dim=1)
                        real[i, :, m] = out.numpy()[:, REAL_CLASS]
        saved = np.array([r['liveness'] for r in rows])
        error = np.abs(real[:, 0].mean(axis=1) - saved).max()
        np.savez(os.path.join(out_dir, lab.run + '.npz'), real=real,
                 frame=[r['frame'] for r in rows], face=[r['face'] for r in rows])
        print(f'{lab.run}: {len(rows)} faces, largest difference of "base" from the saved score {error:.6f}',
              flush=True)


def load(labels, eval_dir, exp_dir):
    """Per run: (frames of the labelled part, real scores, {(frame, face): row})."""
    out = {}
    for lab in labels:
        _, frames = ev.read_results(os.path.join(eval_dir, lab.run + '.csv'))
        with np.load(os.path.join(exp_dir, lab.run + '.npz')) as data:
            keys = {(int(f), int(k)): i for i, (f, k) in enumerate(zip(data['frame'], data['face']))}
            out[lab.run] = (ev.segment(frames, lab.from_s, lab.to_s), data['real'], keys)
    return out


def table(labels, runs, confidence=0.6):
    print('percent of faces judged live (threshold 0.5) as mean / 2.7 model / 4x model, per crop variant')
    print(f'{"":36} |  n   | ' + ' | '.join(f'{v:^18}' for v in VARIANTS))
    for kind, low in (('fake', 0), ('real', 85), ('real', 140)):
        for lab in labels:
            if lab.kind != kind:
                continue
            frames, real, keys = runs[lab.run]
            rows = [keys[(fr.index, k)] for fr in frames for k, f in enumerate(fr.faces)
                    if f.det_score >= confidence and f.w >= low]
            if not rows:
                continue
            part = real[rows]
            cells = []
            for v in range(len(VARIANTS)):
                shares = [100 * (x >= 0.5).mean() for x in (part[:, v].mean(axis=1), part[:, v, 0], part[:, v, 1])]
                cells.append(' '.join(f'{x:5.1f}' for x in shares) + ' ')
            print(f'{kind} {low or "":>3} {lab.run:27} | {len(rows):4} | ' + ' | '.join(cells))


def search(labels, runs):
    def mix(v, w4):
        return lambda real: (1 - w4) * real[:, v, 0] + w4 * real[:, v, 1]

    sources = {}
    for v, name in enumerate(VARIANTS):
        for w4 in (0, 0.25, 0.5, 0.75, 1):
            sources[f'{name} w4={w4}'] = mix(v, w4)
        sources[f'{name} min'] = lambda real, v=v: real[:, v].min(axis=1)
    for a, b in itertools.combinations(range(len(VARIANTS)), 2):
        sources[f'{VARIANTS[a]} + {VARIANTS[b]}'] = lambda real, p=(a, b): real[:, list(p)].mean(axis=(1, 2))

    def judge(source, threshold, mean):
        s = ev.Settings(liveness_threshold=threshold, min_mean_liveness=mean)
        return {lab.run: (ls.judge_fake if lab.kind == 'fake' else ls.judge_real)(clips[source][lab.run], s, RATES)
                for lab in labels}

    clips = {}
    for name, fuse in sources.items():
        clips[name] = {}
        for run, (frames, real, keys) in runs.items():
            scores = fuse(real)
            clips[name][run] = [
                ev.Frame(fr.index, fr.t, [dataclasses.replace(f, liveness=float(scores[keys[(fr.index, k)]]))
                                          for k, f in enumerate(fr.faces)]) for fr in frames]
    today = judge('base w4=0.5', 0.5, 0.6)
    found = []
    for name in sources:
        for threshold, mean in itertools.product((0.4, 0.5, 0.6, 0.7), (0.6, 0.7, 0.8, 0.85, 0.9)):
            bad = ls.failures(judge(name, threshold, mean), today, ['tilt'])
            fake = sum('fake events' in b for b in bad)
            found.append((len(bad), fake, f'{name}, threshold {threshold}, vote mean {mean}', bad))
    found.sort(key=lambda f: f[:2])
    safe = [f for f in found if not f[1]]
    print(f'{len(found)} settings: {sum(not f[0] for f in found)} pass, {len(safe)} stop every fake')
    print('fewest failures among those that stop every fake:')
    for n, _, name, bad in safe[:10]:
        print(f'  {n}: {name}: ' + '; '.join(bad))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['score', 'table', 'search'])
    p.add_argument('labels')
    p.add_argument('eval_dir')
    p.add_argument('dirs', nargs='+', help='score: clip folder and output folder; table, search: output folder')
    a = p.parse_args()
    if len(a.dirs) != (2 if a.command == 'score' else 1):
        p.error('score needs a clip folder and an output folder, the others only the output folder')
    labels = ls.read_labels(a.labels)
    if a.command == 'score':
        return score(labels, a.eval_dir, *a.dirs)
    runs = load(labels, a.eval_dir, a.dirs[0])
    return table(labels, runs) if a.command == 'table' else search(labels, runs)


if __name__ == '__main__':
    main()
