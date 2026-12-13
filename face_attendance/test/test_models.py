"""Runs the real detector and MiniFASNet models on Minivision's sample images.

image_T1 is a real face; image_F1 and image_F2 are photo/screen attacks.
Skipped if PyTorch is not installed.
"""
import os

import cv2
import pytest

from face_attendance.detector import Box, FaceDetector
from face_attendance.liveness import expanded_crop_box, is_too_far, parse_model_name, to_model_frame

HERE = os.path.dirname(__file__)
MODELS = os.path.join(HERE, '..', 'models')
DATA = os.path.join(HERE, 'data')


@pytest.fixture(scope='module')
def detector():
    return FaceDetector(os.path.join(MODELS, 'detection', 'deploy.prototxt'),
                        os.path.join(MODELS, 'detection', 'Widerface-RetinaFace.caffemodel'))


@pytest.fixture(scope='module')
def classifier():
    pytest.importorskip('torch')
    from face_attendance.liveness import LivenessClassifier
    return LivenessClassifier(os.path.join(MODELS, 'anti_spoof'))


def load(name):
    img = cv2.imread(os.path.join(DATA, name))
    assert img is not None
    return img


@pytest.mark.parametrize('name', ['image_T1.jpg', 'image_F1.jpg', 'image_F2.jpg'])
def test_detects_one_face(detector, name):
    assert len(detector.detect(load(name))) == 1


def test_is_too_far_limit():
    assert is_too_far(84, 85) and not is_too_far(85, 85)
    assert not is_too_far(1, 0)      # 0 turns the limit off


def test_no_face_in_blank_image(detector):
    assert detector.detect(load('image_T1.jpg') * 0) == []


def test_real_face_is_live(detector, classifier):
    img = load('image_T1.jpg')
    assert classifier.score(img, detector.detect(img))[0] > 0.9


@pytest.mark.parametrize('name', ['image_F1.jpg', 'image_F2.jpg'])
def test_spoof_is_rejected(detector, classifier, name):
    img = load(name)
    assert classifier.score(img, detector.detect(img))[0] < 0.5


def test_scores_several_faces_at_once(detector, classifier):
    img = load('image_T1.jpg')
    box = detector.detect(img)[0]
    assert len(classifier.score(img, [box, box, box])) == 3


def test_parse_model_name():
    assert parse_model_name('2.7_80x80_MiniFASNetV2.pth') == (80, 80, 'MiniFASNetV2', 2.7)
    assert parse_model_name('4_0_0_80x80_MiniFASNetV1SE.pth') == (80, 80, 'MiniFASNetV1SE', 4.0)


def test_crop_box_stays_inside_image():
    l, t, r, b = expanded_crop_box(640, 480, Box(600, 440, 40, 40), scale=4.0)
    assert 0 <= l < r <= 639 and 0 <= t < b <= 479


def test_model_frame_is_3_by_4():
    import numpy as np
    frame, boxes = to_model_frame(np.zeros((480, 640, 3), np.uint8), [Box(320, 100, 100, 120)])
    assert frame.shape[:2] == (480, 360)
    assert boxes[0].x == 180 and boxes[0].w == 56
