"""Multi-face detector (RetinaFace SSD, Caffe model run through OpenCV DNN).

Adapted from Silent-Face-Anti-Spoofing by Minivision (Apache License 2.0),
https://github.com/minivision-ai/Silent-Face-Anti-Spoofing (commit b6d5f04).
Changes: returns every face above the confidence threshold, not only the best one.

Same model and preprocessing as the standalone app, but returns every face
above the confidence threshold instead of only the most confident one.
"""
from dataclasses import dataclass
import math
from typing import List, Optional

import cv2
import numpy as np


@dataclass(frozen=True)
class Box:
    """Axis-aligned face box in pixels (x, y = top-left corner)."""

    x: int
    y: int
    w: int
    h: int
    score: float = 1.0

    @property
    def center(self):
        return (self.x + self.w / 2.0, self.y + self.h / 2.0)

    def as_trbl(self):
        """(top, right, bottom, left), the order face_recognition expects."""
        return (self.y, self.x + self.w, self.y + self.h, self.x)


# How large the detector's input is (parameter `detector_input`):
#   small            shrink the frame to about 192x192 pixels in area first (the original get_bbox(); fastest)
#   full             the whole frame (640x480: about 5 times the time of small)
#   small_then_full  small, and one more pass on the whole frame when small finds no face at the threshold
INPUT_MODES = ('small', 'full', 'small_then_full')
SMALL_AREA_SIDE = 192


def check_input_mode(mode: str) -> str:
    if mode not in INPUT_MODES:
        raise ValueError(f'detector_input must be one of {", ".join(INPUT_MODES)}, got {mode!r}')
    return mode


class FaceDetector:
    def __init__(self, prototxt: str, caffemodel: str,
                 confidence_threshold: float = 0.6, min_face_size: int = 40,
                 input_mode: str = 'small', retry_confidence: Optional[float] = None):
        self.net = cv2.dnn.readNetFromCaffe(prototxt, caffemodel)
        self._model_files = (prototxt, caffemodel)
        # The retry pass of small_then_full gets its own net: switching one net between two input
        # sizes makes OpenCV set it up again each time (34 ms against 21 ms per frame, i5-4570).
        self._full_net = None
        self.confidence_threshold = confidence_threshold
        self.min_face_size = min_face_size
        self.input_mode = check_input_mode(input_mode)
        # small_then_full retries when no box reaches this score (default: the confidence threshold).
        # The offline evaluation detects at a lower threshold and passes the node's one here.
        self.retry_confidence = retry_confidence
        self.full_passes = 0

    def detect(self, bgr: np.ndarray) -> List[Box]:
        if self.input_mode == 'full':
            return self._detect(bgr, shrink=False)
        boxes = self._detect(bgr, shrink=True)
        if self.input_mode == 'small_then_full':
            need = self.confidence_threshold if self.retry_confidence is None else self.retry_confidence
            if not any(b.score >= need for b in boxes):
                self.full_passes += 1
                full = self._detect(bgr, shrink=False)
                if any(b.score >= need for b in full):
                    return full
        return boxes

    def _detect(self, bgr: np.ndarray, shrink: bool) -> List[Box]:
        height, width = bgr.shape[:2]
        img = bgr
        # Same downscaling as the original get_bbox(): about 192x192 pixels in area.
        if shrink and width * height >= SMALL_AREA_SIDE * SMALL_AREA_SIDE:
            aspect = width / height
            img = cv2.resize(bgr, (int(SMALL_AREA_SIDE * math.sqrt(aspect)), int(SMALL_AREA_SIDE / math.sqrt(aspect))),
                             interpolation=cv2.INTER_LINEAR)
        net = self.net
        if not shrink and self.input_mode == 'small_then_full':
            if self._full_net is None:
                self._full_net = cv2.dnn.readNetFromCaffe(*self._model_files)
            net = self._full_net
        blob = cv2.dnn.blobFromImage(img, 1, mean=(104, 117, 123))
        net.setInput(blob, 'data')
        out = net.forward('detection_out').reshape(-1, 7)

        boxes = []
        for row in out:
            score = float(row[2])
            if score < self.confidence_threshold:
                continue
            left = int(np.clip(row[3] * width, 0, width - 1))
            top = int(np.clip(row[4] * height, 0, height - 1))
            right = int(np.clip(row[5] * width, 0, width - 1))
            bottom = int(np.clip(row[6] * height, 0, height - 1))
            w, h = right - left + 1, bottom - top + 1
            if min(w, h) < self.min_face_size:
                continue
            boxes.append(Box(left, top, w, h, score))
        boxes.sort(key=lambda b: b.score, reverse=True)
        return boxes
