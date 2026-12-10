"""Multi-face detector (RetinaFace SSD, Caffe model run through OpenCV DNN).

Adapted from Silent-Face-Anti-Spoofing by Minivision (Apache License 2.0),
https://github.com/minivision-ai/Silent-Face-Anti-Spoofing (commit b6d5f04).
Changes: returns every face above the confidence threshold, not only the best one.

Same model and preprocessing as the standalone app, but returns every face
above the confidence threshold instead of only the most confident one.
"""
from dataclasses import dataclass
import math
from typing import List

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


class FaceDetector:
    def __init__(self, prototxt: str, caffemodel: str,
                 confidence_threshold: float = 0.6, min_face_size: int = 40):
        self.net = cv2.dnn.readNetFromCaffe(prototxt, caffemodel)
        self.confidence_threshold = confidence_threshold
        self.min_face_size = min_face_size

    def detect(self, bgr: np.ndarray) -> List[Box]:
        height, width = bgr.shape[:2]
        img = bgr
        # Same downscaling as the original get_bbox(): about 192x192 pixels in area.
        if width * height >= 192 * 192:
            aspect = width / height
            img = cv2.resize(bgr, (int(192 * math.sqrt(aspect)), int(192 / math.sqrt(aspect))),
                             interpolation=cv2.INTER_LINEAR)
        blob = cv2.dnn.blobFromImage(img, 1, mean=(104, 117, 123))
        self.net.setInput(blob, 'data')
        out = self.net.forward('detection_out').reshape(-1, 7)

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
