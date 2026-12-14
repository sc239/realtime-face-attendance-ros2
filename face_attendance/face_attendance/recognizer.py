"""Face embeddings (dlib via face_recognition) and the enrolled-face database.

Changes from the standalone app:
  * Embeddings are computed only for boxes the detector already found, so dlib
    does not run its own (slower) face detection on every frame.
  * Matching picks the closest enrolled face, not the first one under the
    tolerance, so the result no longer depends on file order.
  * A person can have several samples (for example in different light); the
    distance to a person is the distance to their closest sample.
  * Old db/<name>.pickle files from the standalone app still load.
"""
import os
import pickle
import re
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .detector import Box

UNKNOWN = 'unknown'
_SAFE_NAME = re.compile(r'^[\w\- .]{1,64}$')


class FaceEncoder:
    """128-d face embeddings from dlib's ResNet, through the face_recognition package."""

    def __init__(self, num_jitters: int = 1):
        import face_recognition  # imported here so the rest of the package works without dlib
        self._fr = face_recognition
        self.num_jitters = num_jitters

    def encode(self, rgb: np.ndarray, boxes: Sequence[Box]) -> List[np.ndarray]:
        if not boxes:
            return []
        locations = [b.as_trbl() for b in boxes]
        return self._fr.face_encodings(rgb, known_face_locations=locations,
                                       num_jitters=self.num_jitters)


class FaceDatabase:
    """Enrolled faces stored as one <name>.npy file per person in a folder.

    A file holds one embedding, shape (128,), or several samples of the person, shape (samples, 128).
    """

    def __init__(self, directory: str, tolerance: float = 0.6):
        self.directory = os.path.expanduser(directory)
        self.tolerance = tolerance
        self._names: List[str] = []
        self._owner: List[str] = []         # the name behind every row of _matrix
        self._matrix = np.zeros((0, 128), dtype=np.float64)
        os.makedirs(self.directory, exist_ok=True)
        self.reload()

    def __len__(self):
        return len(self._names)

    @property
    def names(self) -> List[str]:
        return list(self._names)

    def reload(self) -> None:
        entries: Dict[str, np.ndarray] = {}
        for fname in sorted(os.listdir(self.directory)):
            path = os.path.join(self.directory, fname)
            stem, ext = os.path.splitext(fname)
            if ext == '.npy':
                entries[stem] = np.load(path)
            elif ext == '.pickle' and stem not in entries:
                # Format written by the original Tkinter app.
                with open(path, 'rb') as f:
                    entries[stem] = np.asarray(pickle.load(f), dtype=np.float64)
        samples = {n: np.atleast_2d(e) for n, e in entries.items()}
        self._names = list(samples)
        self._owner = [n for n, e in samples.items() for _ in e]
        self._matrix = (np.concatenate(list(samples.values()))
                        if samples else np.zeros((0, 128), dtype=np.float64))

    def samples(self, name: str) -> int:
        """Number of samples stored for a person (0: not enrolled)."""
        return self._owner.count(name)

    def add(self, name: str, embedding: np.ndarray, keep_samples: bool = False) -> None:
        """Enroll a person. An existing entry is replaced, or extended by one sample with `keep_samples`."""
        name = name.strip()
        if not _SAFE_NAME.match(name):
            raise ValueError('Name must be 1-64 letters, digits, spaces, dots, dashes or underscores.')
        if name == UNKNOWN:
            raise ValueError(f'"{UNKNOWN}" is reserved.')
        embedding = np.asarray(embedding, dtype=np.float64)
        if keep_samples and name in self._names:
            old = self._matrix[[i for i, owner in enumerate(self._owner) if owner == name]]
            embedding = np.vstack([old, embedding])
        np.save(os.path.join(self.directory, f'{name}.npy'), embedding)
        self.reload()

    def match(self, embedding: np.ndarray) -> Tuple[str, float]:
        """Return (name, distance). name is UNKNOWN if nobody is within tolerance."""
        if len(self._names) == 0:
            return UNKNOWN, -1.0
        distances = np.linalg.norm(self._matrix - embedding[None, :], axis=1)
        best = int(np.argmin(distances))
        distance = float(distances[best])
        return (self._owner[best] if distance <= self.tolerance else UNKNOWN), distance

    def closest(self, embedding: np.ndarray) -> Optional[Tuple[str, float]]:
        if len(self._names) == 0:
            return None
        distances = np.linalg.norm(self._matrix - embedding[None, :], axis=1)
        best = int(np.argmin(distances))
        return self._owner[best], float(distances[best])
