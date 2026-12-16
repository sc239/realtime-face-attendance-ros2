# Bundled models

## Anti-spoofing weights (MiniFASNet)

| File | Network, crop scale | Source |
|---|---|---|
| `face_attendance/models/anti_spoof/2.7_80x80_MiniFASNetV2.pth` | MiniFASNetV2, 2.7 | Minivision, [Silent-Face-Anti-Spoofing](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing), commit `b6d5f04`, `resources/anti_spoof_models/` |
| `face_attendance/models/anti_spoof/4_0_0_80x80_MiniFASNetV1SE.pth` | MiniFASNetV1SE, 4.0 | same |

**Licence:** Apache License 2.0. Checked on 2026-12-16 through GitHub's licence API for the upstream repository
(`LICENSE`, SPDX `Apache-2.0`).

**Provenance of the originals.** The files added in `cf0cea9` (2026-12-10) are byte for byte the upstream files at
`b6d5f04`: their git blob hashes match the upstream tree (`47c4af20...` and `55a25b31...`, checked on 2026-12-16).

| File | SHA256 of the original (legacy torch format) | SHA256 after conversion (zip format) |
|---|---|---|
| `2.7_80x80_MiniFASNetV2.pth` | `a5eb02e1843f19b5386b953cc4c9f011c3f985d0ee2bb9819eea9a142099bec0` | `a62e40ee2c38367f4e25baf41f3e14e6b65df340839acaa4dcae5a66cd9ea55d` |
| `4_0_0_80x80_MiniFASNetV1SE.pth` | `84ee1d37d96894d5e82de5a57df044ef80a58be2b218b5ed7cdfd875ec2f5990` | `316411725d08e3d446c81c37d1e9463d930381074dc02c73856672513f2a853f` |

**Conversion (2026-12-16, [D33](decisions.md#d33-re-save-the-liveness-weights-in-the-zip-format-and-load-them-with-weights_onlytrue)).**
The originals use torch's legacy (non-zip) format, which torch 2.16 refuses to load with `weights_only=True`.
`scripts/convert_weights.py` opened each original with the full unpickler only after its SHA256 matched the table,
saved the same state dict in the zip format and reloaded it with `weights_only=True`. Run with torch 2.15.0 (CPU) in
the dev image; a second run gave the same SHA256. Checks:

- every tensor identical in value, dtype and shape (334 in MiniFASNetV2, 370 in MiniFASNetV1SE);
- liveness of 250 faces from each of `far_upright_P0`, `spoof_screen_close_P0` and `sweep_dim`, original against
  converted weights: largest absolute difference 0 for every model output, node scores identical;
- `eval_clip rescore --variant base` on the same three runs: liveness identical to the stored runs (largest difference
  0.000000), and every score column of the model files identical. Only the crop grey column differs, because it has
  been printed with 2 decimals since `642009c`.

The package loads these files with `weights_only=True` only; a legacy-format file is refused with a message that names
the conversion script.

## Face detector

`face_attendance/models/detection/deploy.prototxt` and `Widerface-RetinaFace.caffemodel`: RetinaFace in Caffe format,
from the same upstream repository and licence (`resources/detection_model/` at `b6d5f04`, git blob hashes match), loaded by OpenCV's DNN module (no torch, so not affected by D33).
