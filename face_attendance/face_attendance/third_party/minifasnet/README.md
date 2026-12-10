# Vendored: Silent-Face-Anti-Spoofing (Minivision)

- Upstream: https://github.com/minivision-ai/Silent-Face-Anti-Spoofing
- Commit: b6d5f04ad78778917853b25c778acef6d5626d15 (2020-08-05)
- Licence: Apache License 2.0 (LICENSE in this folder)

Paths below are relative to the `face_attendance` package folder.

| File in this repo | Upstream file | Changes |
|---|---|---|
| face_attendance/third_party/minifasnet/MiniFASNet.py | src/model_lib/MiniFASNet.py | none |
| models/anti_spoof/2.7_80x80_MiniFASNetV2.pth | resources/anti_spoof_models/ | none |
| models/anti_spoof/4_0_0_80x80_MiniFASNetV1SE.pth | resources/anti_spoof_models/ | none |
| models/detection/deploy.prototxt, Widerface-RetinaFace.caffemodel | resources/detection_model/ | none |
| test/data/image_T1.jpg, image_F1.jpg, image_F2.jpg | images/sample/ | none |
| face_attendance/liveness.py | test.py, src/anti_spoof_predict.py, src/generate_patches.py, src/utility.py | rewritten: models loaded once, batched multi-face scoring |
| face_attendance/detector.py | src/anti_spoof_predict.py (Detection) | rewritten: returns all faces above a threshold |

To update: compare against a newer upstream commit and update this table.
