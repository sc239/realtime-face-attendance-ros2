"""Tests for the per-model liveness diagnostic."""
import os

import cv2
import numpy as np
import pytest

from face_attendance import evaluation as ev
from face_attendance import liveness_models as lm
from face_attendance.detector import Box
from face_attendance.liveness import effective_scale, expanded_crop_box, LivenessClassifier

HERE = os.path.dirname(__file__)
NAMES = ['2.7 V2', '4 V1SE']


def row(frame, live, det=0.9):
    r = {'frame': frame, 't_s': frame / 30, 'face': 0, 'x': 10, 'y': 10, 'w': 120, 'h': 120, 'det_score': det,
         'liveness': live}
    for n in NAMES:
        r.update({f'{n}:print': 0.0, f'{n}:real': live, f'{n}:replay': 1 - live, f'{n}:scale': 2.7})
    return r


def test_crop_scale_is_limited_by_the_image():
    # A 640x480 frame is squashed to 360x480 first, so a 112 px wide face is 63 px wide there.
    assert effective_scale(360, 480, Box(100, 100, 63, 112), 4.0) == 4.0
    assert effective_scale(360, 480, Box(100, 100, 112, 200), 4.0) == pytest.approx(479 / 200)
    left, top, right, bottom = expanded_crop_box(360, 480, Box(100, 100, 112, 200), 4.0)
    assert top == 0 and bottom == 479


def test_pick_takes_both_verdicts_in_time_order():
    rows = [row(i, 0.9 if i < 50 else 0.1) for i in range(100)]
    chosen = lm.pick(rows, 20, ev.Settings())
    assert len(chosen) == 20
    assert sum(r['liveness'] > 0.5 for r in chosen) == 10
    assert [r['frame'] for r in chosen] == sorted(r['frame'] for r in chosen)
    few_spoof = lm.pick([row(i, 0.9 if i < 98 else 0.1) for i in range(100)], 20, ev.Settings())
    assert len(few_spoof) == 20 and sum(r['liveness'] < 0.5 for r in few_spoof) == 2
    assert len(lm.pick([row(0, 0.9), row(1, 0.9, det=0.4)], 20, ev.Settings())) == 1


def test_models_average_to_the_node_score_and_sheet_is_drawn(tmp_path):
    classifier = LivenessClassifier(os.path.join(HERE, '..', 'models', 'anti_spoof'))
    assert classifier.names == NAMES
    bgr = cv2.imread(os.path.join(HERE, 'data', 'image_F1.jpg'))

    class OneBox:
        def detect(self, _):
            return [Box(120, 200, 220, 260, 0.9)]

    path = str(tmp_path / 'm.csv')
    assert lm.run([(0, 0.0, bgr)], OneBox(), classifier, path, {'input': 'x'}) == 1
    names, rows = lm.read(path)
    assert names == NAMES and len(rows) == 1
    score = classifier.score(bgr, OneBox().detect(bgr))[0]
    assert rows[0]['liveness'] == pytest.approx(score, abs=1e-6)
    assert np.mean([rows[0][f'{n}:real'] for n in NAMES]) == pytest.approx(score, abs=1e-5)
    assert 'most likely class, 4 V1SE' in lm.format_models('x', names, rows, ev.Settings())
    sheet = lm.contact_sheet([(0, 0.0, bgr)], rows, names, classifier.crops, ev.Settings(), per_row=1)
    assert sheet.shape == (lm.LABEL + lm.TILE + 6, 2 * lm.TILE + 6, 3)
