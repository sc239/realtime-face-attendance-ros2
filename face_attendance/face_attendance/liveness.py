"""Silent anti-spoofing with Minivision's MiniFASNet ensemble.

Adapted from Silent-Face-Anti-Spoofing by Minivision (Apache License 2.0),
https://github.com/minivision-ai/Silent-Face-Anti-Spoofing (commit b6d5f04).
Changes: models loaded once; scores any number of faces in one batch; weights re-saved in torch's zip format (D33).

Same models, crops and scoring as the standalone app's test(), with two changes:
  * The models are loaded once at start-up. The original reloaded the weights
    from disk on every prediction.
  * It scores any number of given face boxes instead of re-running detection.
"""
import os
import zipfile
from typing import List, Sequence, Tuple

import cv2
import numpy as np

from .detector import Box

LEGACY_FORMAT_HELP = ('{path} is in torch\'s legacy (non-zip) format, which cannot be loaded with weights_only=True. '
                      'Convert it once with scripts/convert_weights.py (it checks the file\'s SHA256 first).')


def load_state_dict(path: str, torch_module, map_location):
    """Load a weight file with weights_only=True; refuse legacy-format files with a clear message."""
    if not zipfile.is_zipfile(path):
        raise ValueError(LEGACY_FORMAT_HELP.format(path=path))
    return torch_module.load(path, map_location=map_location, weights_only=True)


REAL_CLASS = 1  # MiniFASNet classes: 0 = print attack, 1 = real, 2 = replay attack


def is_too_far(face_width_px: float, min_liveness_face_px: int) -> bool:
    """True if the face is too small for a liveness verdict (0 turns the limit off)."""
    return face_width_px < min_liveness_face_px


def parse_model_name(model_name: str) -> Tuple[int, int, str, float]:
    """'2.7_80x80_MiniFASNetV2.pth' -> (80, 80, 'MiniFASNetV2', 2.7). scale is None for 'org_'."""
    info = model_name.split('_')[0:-1]
    h_input, w_input = info[-1].split('x')
    model_type = model_name.split('.pth')[0].split('_')[-1]
    scale = None if info[0] == 'org' else float(info[0])
    return int(h_input), int(w_input), model_type, scale


def expanded_crop_box(src_w: int, src_h: int, box: Box, scale: float) -> Tuple[int, int, int, int]:
    """Grow the face box by `scale` around its centre, shifted to stay inside the image.

    Same logic as CropImage._get_new_box in Silent-Face-Anti-Spoofing.
    Returns (left, top, right, bottom), inclusive.
    """
    scale = effective_scale(src_w, src_h, box, scale)
    new_w, new_h = box.w * scale, box.h * scale
    cx, cy = box.x + box.w / 2, box.y + box.h / 2
    left, top = cx - new_w / 2, cy - new_h / 2
    right, bottom = cx + new_w / 2, cy + new_h / 2
    if left < 0:
        right -= left
        left = 0
    if top < 0:
        bottom -= top
        top = 0
    if right > src_w - 1:
        left -= right - src_w + 1
        right = src_w - 1
    if bottom > src_h - 1:
        top -= bottom - src_h + 1
        bottom = src_h - 1
    return int(left), int(top), int(right), int(bottom)


def effective_scale(src_w: int, src_h: int, box: Box, scale: float) -> float:
    """The crop scale really used: a crop larger than the image is shrunk to fit."""
    return min((src_h - 1) / box.h, (src_w - 1) / box.w, scale)


def to_model_frame(bgr: np.ndarray, boxes: Sequence[Box]) -> Tuple[np.ndarray, List[Box]]:
    """Squash the frame to 3:4 (width:height), as the models were trained on, and rescale boxes."""
    h, w = bgr.shape[:2]
    new_w = int(h * 3 / 4)
    if new_w == w:
        return bgr, list(boxes)
    sx = new_w / w
    frame = cv2.resize(bgr, (new_w, h))
    scaled = [Box(int(b.x * sx), b.y, max(1, int(b.w * sx)), b.h, b.score) for b in boxes]
    return frame, scaled


class LivenessClassifier:
    def __init__(self, model_dir: str, device: str = 'cpu'):
        import torch
        import torch.nn.functional as F
        from .third_party.minifasnet import MODEL_MAPPING

        self._torch = torch
        self._softmax = F.softmax
        self.device = torch.device(device if (device == 'cpu' or torch.cuda.is_available()) else 'cpu')
        self.models = []  # (model, h, w, scale)
        self.names = []   # crop scale and network, e.g. '2.7 V2'
        for fname in sorted(os.listdir(model_dir)):
            if not fname.endswith('.pth'):
                continue
            h, w, model_type, scale = parse_model_name(fname)
            kernel = ((h + 15) // 16, (w + 15) // 16)
            model = MODEL_MAPPING[model_type](conv6_kernel=kernel).to(self.device)
            state = load_state_dict(os.path.join(model_dir, fname), torch, self.device)
            if next(iter(state)).startswith('module.'):
                state = {k[len('module.'):]: v for k, v in state.items()}
            model.load_state_dict(state)
            model.eval()
            self.models.append((model, h, w, scale))
            self.names.append(f'{"full" if scale is None else f"{scale:g}"} {model_type.replace("MiniFASNet", "")}')
        if not self.models:
            raise FileNotFoundError(f'No MiniFASNet .pth files in {model_dir}')

    def crops(self, bgr: np.ndarray, boxes: Sequence[Box]) -> List[List[np.ndarray]]:
        """The BGR inputs of every model, one per face: crops()[model][face]."""
        frame, boxes = to_model_frame(bgr, boxes)
        src_h, src_w = frame.shape[:2]
        out = []
        for _, h, w, scale in self.models:
            crops = []
            for b in boxes:
                if scale is None:
                    crops.append(cv2.resize(frame, (w, h)))
                else:
                    l, t, r, btm = expanded_crop_box(src_w, src_h, b, scale)
                    crops.append(cv2.resize(frame[t:btm + 1, l:r + 1], (w, h)))
            out.append(crops)
        return out

    def score_models(self, bgr: np.ndarray, boxes: Sequence[Box]) -> np.ndarray:
        """Class probabilities of every model, shape (models, faces, 3)."""
        torch = self._torch
        out = np.zeros((len(self.models), len(boxes), 3), dtype=np.float64)
        if not boxes:
            return out
        with torch.no_grad():
            for m, ((model, _, _, _), crops) in enumerate(zip(self.models, self.crops(bgr, boxes))):
                # BGR, HWC -> CHW, 0..255 like the original
                batch = torch.from_numpy(np.stack([c.transpose(2, 0, 1) for c in crops])).float().to(self.device)
                out[m] = self._softmax(model(batch), dim=1).cpu().numpy()
        return out

    def score(self, bgr: np.ndarray, boxes: Sequence[Box]) -> List[float]:
        """Probability that each face is real, in [0, 1]: the mean over the models."""
        if not boxes:
            return []
        return (self.score_models(bgr, boxes).sum(axis=0)[:, REAL_CLASS] / len(self.models)).tolist()
