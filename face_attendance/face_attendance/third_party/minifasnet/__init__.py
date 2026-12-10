"""MiniFASNet anti-spoofing models from Minivision's Silent-Face-Anti-Spoofing.

Source: https://github.com/minivision-ai/Silent-Face-Anti-Spoofing
License: Apache 2.0 (see LICENSE in this folder). MiniFASNet.py is unmodified.
"""
from .MiniFASNet import MiniFASNetV1, MiniFASNetV1SE, MiniFASNetV2, MiniFASNetV2SE

MODEL_MAPPING = {
    'MiniFASNetV1': MiniFASNetV1,
    'MiniFASNetV2': MiniFASNetV2,
    'MiniFASNetV1SE': MiniFASNetV1SE,
    'MiniFASNetV2SE': MiniFASNetV2SE,
}

__all__ = ['MODEL_MAPPING']
