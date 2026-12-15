"""detector_input: which input sizes the detector runs, with a stub instead of the Caffe net."""
import numpy as np
import pytest

from face_attendance import detector as D


class StubNet:
    """Answers each forward() with the score given for the input width: small input about 221 px, full 640."""

    def __init__(self, small_score, full_score):
        self.scores = {'small': small_score, 'full': full_score}
        self.widths = []

    def setInput(self, blob, name):  # noqa: N802 (OpenCV name)
        self.widths.append(blob.shape[3])

    def forward(self, name):
        score = self.scores['full' if self.widths[-1] == 640 else 'small']
        return np.array([[0, 1, score, 0.4, 0.2, 0.7, 0.7]], dtype=np.float32)


def make(mode, small_score, full_score, confidence=0.6, retry_confidence=None):
    det = D.FaceDetector.__new__(D.FaceDetector)
    det.net = StubNet(small_score, full_score)
    det._full_net = det.net   # one stub records both passes
    det.confidence_threshold = confidence
    det.min_face_size = 40
    det.input_mode = D.check_input_mode(mode)
    det.retry_confidence = retry_confidence
    det.full_passes = 0
    return det


FRAME = np.zeros((480, 640, 3), np.uint8)


def test_small_is_the_default_and_runs_once():
    assert D.FaceDetector.__init__.__defaults__[2] == 'small'
    det = make('small', 0.9, 0.9)
    assert len(det.detect(FRAME)) == 1
    assert det.net.widths == [221]


def test_full_runs_the_whole_frame_once():
    det = make('full', 0.0, 0.9)
    assert len(det.detect(FRAME)) == 1
    assert det.net.widths == [640]


def test_retry_only_when_small_finds_nothing():
    det = make('small_then_full', 0.9, 0.9)
    det.detect(FRAME)
    assert det.net.widths == [221] and det.full_passes == 0

    det = make('small_then_full', 0.1, 0.9)
    boxes = det.detect(FRAME)
    assert det.net.widths == [221, 640] and det.full_passes == 1
    assert boxes[0].score == pytest.approx(0.9)


def test_retry_that_finds_nothing_keeps_the_small_result():
    det = make('small_then_full', 0.1, 0.2)
    assert det.detect(FRAME) == []
    assert det.full_passes == 1


def test_retry_follows_the_node_threshold_when_evaluating_lower():
    # eval_clip detects at 0.3 and passes the node's 0.6: a 0.45 box from the small pass must still retry
    det = make('small_then_full', 0.45, 0.95, confidence=0.3, retry_confidence=0.6)
    boxes = det.detect(FRAME)
    assert det.full_passes == 1 and boxes[0].score == pytest.approx(0.95)


def test_retry_pass_has_its_own_net():
    det = make('small_then_full', 0.1, 0.9)
    retry_net = StubNet(0.1, 0.9)
    det._full_net = retry_net
    det.detect(FRAME)
    assert det.net.widths == [221] and retry_net.widths == [640]


def test_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        D.check_input_mode('large')
