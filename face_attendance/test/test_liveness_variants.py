"""Tests for the experimental liveness variants (E16 to E18, D18)."""
import os

import cv2
import numpy as np
import pytest

from face_attendance import liveness_variants as lv
from face_attendance.detector import Box

HERE = os.path.dirname(__file__)
MODELS = os.path.join(HERE, '..', 'models')
DATA = os.path.join(HERE, 'data')


def test_names_parse():
    for name in lv.names():
        assert lv.parse(name).name == name
    assert lv.parse('base') == lv.Variant('base')
    assert lv.parse('tta3').box_scales == (0.92, 1.0, 1.08)
    assert lv.parse('box1.08').box_scales == (1.08,)
    assert lv.parse('gamma_dark').brighten == 'gamma'


@pytest.mark.parametrize('name', ['box1.3', 'boxx', 'gamma', ''])
def test_unknown_variant(name):
    with pytest.raises(ValueError):
        lv.parse(name)


def test_scale_one_is_the_same_box():
    b = Box(10, 20, 100, 110, 0.9)
    assert lv.scale_box(b, 1.0, 640, 480) is b


@pytest.mark.parametrize('s', [0.85, 0.92, 1.08, 1.15])
def test_scale_keeps_the_centre(s):
    b = Box(200, 150, 120, 130, 0.8)
    r = lv.scale_box(b, s, 640, 480)
    assert abs(r.w - 120 * s) <= 1 and abs(r.h - 130 * s) <= 1
    assert abs((r.x + r.w / 2) - 260) <= 1 and abs((r.y + r.h / 2) - 215) <= 1
    assert r.score == 0.8


@pytest.mark.parametrize('box', [Box(0, 0, 200, 220), Box(560, 400, 80, 80), Box(-5, 300, 100, 180)])
def test_scaled_box_stays_inside(box):
    for s in lv.BOX_SCALES:
        r = lv.scale_box(box, s, 640, 480)
        assert r.x >= 0 and r.y >= 0 and r.x + r.w <= 640 and r.y + r.h <= 480


def test_bright_crop_is_unchanged():
    rng = np.random.default_rng(0)
    crop = rng.integers(90, 200, (60, 50, 3), dtype=np.uint8)
    assert lv.mean_grey(crop) >= lv.DARK_MEAN
    for mode in ('gamma', 'clahe'):
        assert lv.brighten(crop, mode) is crop
    assert lv.brighten(crop, None) is crop


def test_gamma_brings_a_dark_crop_to_the_target():
    rng = np.random.default_rng(1)
    crop = rng.integers(10, 90, (60, 50, 3), dtype=np.uint8)
    out = lv.brighten(crop, 'gamma')
    assert out.shape == crop.shape and out.dtype == np.uint8
    assert abs(lv.mean_grey(out) - lv.TARGET_MEAN) < 5


def test_clahe_changes_a_dark_crop():
    rng = np.random.default_rng(2)
    crop = rng.integers(10, 70, (64, 64, 3), dtype=np.uint8)
    out = lv.brighten(crop, 'clahe')
    assert out.shape == crop.shape and out.dtype == np.uint8
    assert not np.array_equal(out, crop)


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.01
        return self.t


def _rows():
    head = ['frame', 't_s', 'face', 'x', 'y', 'w', 'h', 'det_score', 'nearest', 'match_distance', 'liveness']
    vals = [[0, '0.0000', 0, 10, 10, 50, 50, '0.900000', 'p', '0.300000', '0.100000'],
            [0, '0.0000', 1, 70, 10, 50, 50, '0.800000', 'q', '0.700000', '0.200000'],
            [1, '0.0333', -1, '', '', '', '', '', '', '', ''],
            [2, '0.0667', 0, 20, 20, 60, 60, '0.950000', 'p', '0.310000', '0.300000']]
    return [dict(zip(head, map(str, v))) for v in vals]


class StubScorer:
    class classifier:
        names = ['a', 'b']

    def score_variant(self, bgr, boxes, variant):
        probs = np.zeros((2, len(boxes), 3))
        probs[:, :, 1] = 0.5 if variant.name == 'base' else 0.75
        return probs, np.full((2, len(boxes)), 100.0)


def test_rescore_keeps_rows_and_replaces_liveness():
    frames = [(i, i / 30, np.zeros((480, 640, 3), np.uint8)) for i in range(3)]
    out = lv.rescore(frames, _rows(), StubScorer(), [lv.parse('base'), lv.parse('tta3')], clock=FakeClock())
    res, mod, secs, count = out['base']
    assert [r['face'] for r in res] == ['0', '1', '-1', '0']
    assert [r['liveness'] for r in res] == ['0.500000', '0.500000', '', '0.500000']
    assert res[0]['match_distance'] == '0.300000' and res[1]['nearest'] == 'q'
    assert count == 3 and len(mod) == 3 and mod[0]['a:real'] == '0.500000' and mod[0]['b:grey'] == '100.00'
    assert out['tta3'][0][0]['liveness'] == '0.750000'


def test_rescore_face_stride():
    frames = [(i, i / 30, np.zeros((480, 640, 3), np.uint8)) for i in range(3)]
    res, mod, _, count = lv.rescore(frames, _rows(), StubScorer(), [lv.parse('base')], face_stride=2,
                                    clock=FakeClock())['base']
    assert count == 2 and [(r['frame'], r['face']) for r in res] == [('0', '0'), ('1', '-1'), ('2', '0')]


def test_base_reproduces_the_classifier():
    pytest.importorskip('torch')
    from face_attendance.liveness import LivenessClassifier
    classifier = LivenessClassifier(os.path.join(MODELS, 'anti_spoof'))
    img = cv2.imread(os.path.join(DATA, 'image_T1.jpg'))
    boxes = [Box(100, 120, 180, 200, 0.9), Box(40, 60, 90, 100, 0.7)]
    probs, greys = lv.VariantScorer(classifier).score_variant(img, boxes, lv.parse('base'))
    assert np.array_equal(probs, classifier.score_models(img, boxes))
    assert greys.shape == (2, 2) and (greys > 0).all()
