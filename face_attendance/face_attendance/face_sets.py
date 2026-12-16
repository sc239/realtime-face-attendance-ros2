"""Throwaway sets of enrolled faces for evaluations, kept apart from the real enrolled faces.

A set is a folder in the same format as the node's face_db_dir (<name>.npy per person) plus a marker file.
Only folders with the marker are ever written to, so a mistyped path cannot change the real data.
"""
import os
import shutil
from typing import List, Optional, Tuple

import cv2
import numpy as np

from .recognizer import FaceDatabase

MARKER = 'EVALUATION_FACE_SET'
MARKER_TEXT = 'Throwaway face set made by `eval_clip enroll`. Safe to delete.\n'


def prepare(directory: str, real_dir: str, copy_from: Optional[str] = None) -> FaceDatabase:
    """Create or reopen the set in `directory`; a new one starts with copies of the faces in `copy_from`.

    Refuses the real face folder, anything next to or inside it, and any non-empty folder without the marker.
    """
    target = os.path.realpath(os.path.expanduser(directory))
    data = os.path.dirname(os.path.realpath(os.path.expanduser(real_dir)))   # faces/ and attendance.db live here
    if os.path.commonpath([target, data]) in (data, target):
        raise ValueError(f'{directory} is the real data folder {data}, or inside or above it; use another folder')
    marker = os.path.join(target, MARKER)
    if os.path.isdir(target) and os.listdir(target) and not os.path.exists(marker):
        raise ValueError(f'{directory} has files in it and is not a throwaway face set; use a new folder')
    if not os.path.exists(marker):
        faces: List[str] = []
        if copy_from:
            source = os.path.expanduser(copy_from)
            if not os.path.isdir(source):
                raise ValueError(f'no face folder {copy_from}')
            faces = [os.path.join(source, f) for f in sorted(os.listdir(source)) if f.endswith(('.npy', '.pickle'))]
        os.makedirs(target, exist_ok=True)
        with open(marker, 'w') as f:
            f.write(MARKER_TEXT)
        for path in faces:
            shutil.copyfile(path, os.path.join(target, os.path.basename(path)))
    return FaceDatabase(target)


def enroll_image(database: FaceDatabase, name: str, bgr: np.ndarray, detector, encoder,
                 add_sample: bool = False) -> Optional[Tuple[str, float]]:
    """Enroll the only face in the image. Returns the nearest person already in the set and the distance.

    With `add_sample` the image becomes one more sample of a person who is already in the set.
    """
    if add_sample != (name.strip() in database.names):
        raise ValueError(f'"{name.strip()}" is not in {database.directory} yet' if add_sample else
                         f'"{name.strip()}" is already in {database.directory} (--add-sample adds another picture)')
    boxes = detector.detect(bgr)
    if len(boxes) != 1:
        raise ValueError(f'need exactly one face in the image, found {len(boxes)}')
    embedding = encoder.encode(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), boxes)[0]
    closest = database.closest(embedding)
    database.add(name, embedding, keep_samples=add_sample)
    return closest
