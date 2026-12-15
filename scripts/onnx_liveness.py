#!/usr/bin/env python3
"""Does the MiniFAS ONNX model of suriAI/face-antispoof-onnx pass the acceptance rule? (B14, experiment only)

The model (Apache-2.0, 128x128 RGB, 1.5x square crop) is not part of this repository. Run inside the dev container,
after `eval_clip run` for every clip of the labels file:

    L=docs/benchmarks/liveness_labels.csv
    python3 scripts/onnx_liveness.py score best_model.onnx $L /clips/eval /clips /clips/onnx_exp [RUN ...]
    python3 scripts/onnx_liveness.py judge $L /clips/eval /clips/onnx_exp [RUN ...]

`score` runs the model on every saved face; RUN limits it to some clips. `judge` runs no model: it tries thresholds and
vote means, alone and averaged with today's score, against the rule of `eval_clip sweep`. Crop and scaling follow the
project's own src/inference/preprocess.py at commit 2f8dd93.
"""
import argparse
import dataclasses
import itertools
import os

import cv2
import numpy as np

from face_attendance import evaluation as ev
from face_attendance import liveness_sweep as ls

SIZE = 128
RATES = (3.0, 6.0, 10.0, 15.0, 0.0)


def model_input(rgb, f):
    """Square 1.5x crop around the face, mirrored where it leaves the image, 0 to 1, channels first."""
    side = int(max(f.w, f.h) * 1.5)
    left, top = int(f.x + f.w / 2 - side / 2), int(f.y + f.h / 2 - side / 2)
    h, w = rgb.shape[:2]
    inside = rgb[max(0, top):min(h, top + side), max(0, left):min(w, left + side)]
    crop = cv2.copyMakeBorder(inside, max(0, -top), max(0, top + side - h), max(0, -left), max(0, left + side - w),
                              cv2.BORDER_REFLECT_101)
    how = cv2.INTER_LANCZOS4 if side < SIZE else cv2.INTER_AREA
    return cv2.resize(crop, (SIZE, SIZE), interpolation=how).transpose(2, 0, 1).astype(np.float32) / 255.0


def score(model, labels, eval_dir, clip_dir, out_dir):
    net = cv2.dnn.readNetFromONNX(model)
    os.makedirs(out_dir, exist_ok=True)
    for lab in labels:
        header, frames = ev.read_results(os.path.join(eval_dir, lab.run + '.csv'))
        video = os.path.join(clip_dir, lab.run + '.mkv')
        if not os.path.exists(video):                   # the sweep runs are called lossless, dim, ...
            video = os.path.join(clip_dir, os.path.basename(header['input']))
        faces = {fr.index: fr.faces for fr in frames}
        rows = []
        for index, _, bgr in ev.iter_frames(video):
            if faces.get(index):
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                for k, f in enumerate(faces[index]):
                    net.setInput(model_input(rgb, f)[None])
                    real, spoof = net.forward().reshape(-1)[:2]
                    rows.append((index, k, 1 / (1 + np.exp(spoof - real))))
        np.save(os.path.join(out_dir, lab.run + '.npy'), np.array(rows))
        print(f'{lab.run}: {len(rows)} faces, {np.mean([r[2] >= 0.5 for r in rows]):.1%} live at 0.5', flush=True)


def judge(labels, eval_dir, exp_dir):
    clips = {}
    for lab in labels:
        _, frames = ev.read_results(os.path.join(eval_dir, lab.run + '.csv'))
        new = {(int(f), int(k)): float(p) for f, k, p in np.load(os.path.join(exp_dir, lab.run + '.npy'))}
        for how, weight in (('today', 0.0), ('new model', 1.0), ('mean of both', 0.5)):
            mixed = [ev.Frame(fr.index, fr.t, [
                dataclasses.replace(f, liveness=(1 - weight) * f.liveness + weight * new[(fr.index, k)])
                for k, f in enumerate(fr.faces)]) for fr in frames]
            clips[(lab.run, how)] = ev.segment(mixed, lab.from_s, lab.to_s)
    settings = [ls.Setting(0.5, 0.6, 'today'), ls.Setting(0.5, 0.6, 'new model'), ls.Setting(0.5, 0.6, 'mean of both')]
    for confidence in (0.6, 0.4):
        s = ev.Settings(detector_confidence=confidence)
        print(f'##### detector confidence {confidence}')
        print(ls.format_sweep(settings, ls.sweep(clips, labels, settings, s, RATES), RATES, ['tilt']))
        grid = settings[:1] + [ls.Setting(t, m, how) for how, t, m in itertools.product(
            ('new model', 'mean of both'), (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9), (0.6, 0.7, 0.8, 0.85, 0.9))]
        results = ls.sweep(clips, labels, grid, s, RATES)
        found = sorted(((ls.failures(r, results[0], ['tilt']), str(g)) for g, r in zip(grid[1:], results[1:])),
                       key=lambda f: len(f[0]))
        safe = [f for f in found if not any('fake events' in b for b in f[0])]
        print(f'\n{len(found)} settings: {sum(not f[0] for f in found)} pass, {len(safe)} stop every fake. Best:')
        for bad, name in safe[:5]:
            print(f'  {len(bad)} failures: {name}: ' + '; '.join(bad))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('score')
    for name in ('model', 'labels', 'eval_dir', 'clip_dir', 'out_dir'):
        a.add_argument(name)
    b = sub.add_parser('judge')
    for name in ('labels', 'eval_dir', 'exp_dir'):
        b.add_argument(name)
    for s in (a, b):
        s.add_argument('runs', nargs='*')
    a = p.parse_args()
    labels = [lab for lab in ls.read_labels(a.labels) if not a.runs or lab.run in a.runs]
    if a.command == 'score':
        score(a.model, labels, a.eval_dir, a.clip_dir, a.out_dir)
    else:
        judge(labels, a.eval_dir, a.exp_dir)


if __name__ == '__main__':
    main()
