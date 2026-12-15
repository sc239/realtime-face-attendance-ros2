#!/usr/bin/env python3
"""How often is a stranger closer than the match tolerance when a person has 1, 2 or 3 enrolled pictures? (A9, E10)

Uses a public face dataset with one folder per person (LFW: lfw/<Person_Name>/<Person_Name>_0001.jpg) as strangers.
Run inside the dev container:

    python3 scripts/stranger_distances.py embed /clips/lfw /clips/eval/lfw_embeddings.npz
    python3 scripts/stranger_distances.py table /clips/eval/lfw_embeddings.npz one.npy two.npy three.npy

`embed` finds and embeds the first picture of every person, and up to 3 pictures of --multi people who have that many,
with the detector and encoder of the node (about 0.25 s per picture on an i5-4570). `table` runs no model. Each .npy
file is one enrolled person, with one row per picture (`eval_clip enroll --add-sample`). One comparison is one stranger
against the closest picture of the person. `table` also enrolls the --multi people of the dataset with 1, 2 and 3 of
their own pictures against everybody else, because one enrolled person says little about others.
Keep the dataset and the embeddings out of git.
"""
import argparse
import glob
import math
import os

import cv2
import numpy as np

LIMITS = (0.50, 0.55, 0.60)


def embed(root, out, multi):
    from face_attendance.detector import FaceDetector
    from face_attendance.recognizer import FaceEncoder
    models = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'face_attendance', 'models')
    detector = FaceDetector(glob.glob(os.path.join(models, '**', '*.prototxt'), recursive=True)[0],
                            glob.glob(os.path.join(models, '**', '*.caffemodel'), recursive=True)[0])
    encoder = FaceEncoder()
    people = sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)))
    files = {p: sorted(glob.glob(os.path.join(root, p, '*.jpg'))) for p in people}
    several = [p for p in people if len(files[p]) >= 3]
    rng = np.random.default_rng(0)
    several = set(rng.choice(several, min(multi, len(several)), replace=False)) if several else set()
    names, numbers, embeddings, missed = [], [], [], 0
    for i, p in enumerate(people):
        for k, path in enumerate(files[p][:3 if p in several else 1]):
            bgr = cv2.imread(path)
            boxes = detector.detect(bgr)
            if not boxes:
                missed += 1
                continue
            h, w = bgr.shape[:2]                        # the named person is in the middle, others may be behind
            box = min(boxes, key=lambda b: math.hypot(b.center[0] - w / 2, b.center[1] - h / 2))
            embeddings.append(encoder.encode(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), [box])[0])
            names.append(p)
            numbers.append(k)
        if i % 500 == 0:
            print(f'{i} of {len(people)} people', flush=True)
    np.savez(out, names=names, numbers=numbers, embeddings=embeddings)
    print(f'{len(names)} pictures of {len(set(names))} people, no face found in {missed}')


def upper_limit(k, n):
    """Upper end of the 95 % Wilson interval for k of n."""
    z, p = 1.96, k / n
    return (p + z * z / (2 * n) + z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def closest(strangers, samples):
    """Distance of every stranger to the closest of the samples."""
    return np.min([np.linalg.norm(strangers - s, axis=1) for s in np.atleast_2d(samples)], axis=0)


def line(label, d):
    cells = []
    for limit in LIMITS:
        k = int((d <= limit).sum())
        cells.append(f'{k:6} = {1e4 * k / len(d):7.1f} (<{1e4 * upper_limit(k, len(d)):6.1f})')
    print(f'{label:32} | {len(d):7} | ' + ' | '.join(cells) + f' | {d.min():.3f} | {np.percentile(d, 1):.3f}')


def table(npz, enrolled):
    with np.load(npz) as data:
        names, numbers, embeddings = data['names'], data['numbers'], data['embeddings']
    first = numbers == 0
    strangers, who = embeddings[first], names[first]
    print('strangers at or below the tolerance: count = per 10,000 comparisons (<upper end of the 95 % interval)')
    heads = ' | '.join(f'{f"tolerance {x:.2f}":^27}' for x in LIMITS)
    print(f'{"enrolled":32} | {"n":>7} | {heads} | closest | 1st percentile')
    for path in enrolled:
        samples = np.atleast_2d(np.load(path))
        line(f'{os.path.basename(path)}, {len(samples)} picture(s)', closest(strangers, samples))
        for i, s in enumerate(samples if len(samples) > 1 else []):
            line(f'  only picture {i + 1}', closest(strangers, s))
    several = [p for p in np.unique(names[numbers == 2]) if set(numbers[names == p]) == {0, 1, 2}]
    if several:
        print(f'{len(several)} people of the dataset enrolled in the same way, all comparisons together (the '
              'interval is too narrow here, the comparisons of one person are not independent):')
        for n in (1, 2, 3):
            line(f'  {n} picture(s)', np.concatenate(
                [closest(strangers[who != p], embeddings[(names == p) & (numbers < n)]) for p in several]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='command', required=True)
    e = sub.add_parser('embed')
    e.add_argument('dataset')
    e.add_argument('out')
    e.add_argument('--multi', type=int, default=200, help='people to embed with 3 pictures')
    t = sub.add_parser('table')
    t.add_argument('embeddings')
    t.add_argument('enrolled', nargs='*', help='.npy files of enrolled people')
    a = p.parse_args()
    if a.command == 'embed':
        embed(a.dataset, a.out, a.multi)
    else:
        table(a.embeddings, a.enrolled)


if __name__ == '__main__':
    main()
