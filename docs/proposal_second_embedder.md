# Proposal: a second embedder (SFace) in agreement with dlib

Status: design only, nothing built (D96). The owner decides; the A clips decide first. Written 2026-12-27.

## Why

dlib's 128-number embeddings put the two people of this project close together: at `match_tolerance` 0.6, 14 of 18
recordings of P0 are logged as P1 when only P1 is enrolled, and all 3 of P1 as P0 (D58, D65). SFace (OpenCV Zoo)
separates the same pair (D79), but alone it recognises P0 1.9 points worse than dlib, weak in backlight (D72, D88).
Requiring both to agree, at the vote level, removed the confusion on our material (D91, log 7zzzf):

| cell | P0 units logged as P1 / P1 clips as P0 (10 fps and every frame) | strangers at 30 enrolled | P0 and P1 still logged |
|---|---|---|---|
| dlib 0.6 alone (shipped) | 14 / 3 | 14.06 % | yes |
| dlib 0.6 AND SFace 0.6725 (recommended) | 3 / 0 | 1.29 % | yes, within 0.33 s |
| dlib 0.6 AND SFace 0.6 (stricter) | 0 / 0 | 0.18 % | yes, within 0.33 s |

In-sample on two people; the A clips (a third person) decide, with the draft rule at the end.

## What is stored per person

- Today: `<face_db_dir>/<name>.npy`, one dlib embedding (or a stack of them with `keep_samples`).
- With the second embedder: the same file, unchanged, **plus** `<face_db_dir>/sface/<name>.npy`, one SFace feature
  (128 float32 numbers, L2-normalised by `FaceRecognizerSF.feature`).
- Why a subfolder and not `<name>.sface.npy`: `FaceDatabase.reload` treats every `*.npy` in the folder as a person, so a
  second file next to the first would enrol a person called `<name>.sface`. A subfolder is skipped by today's code,
  so a database written by the new code still loads in an old build (dlib only), and the reverse direction is handled
  below. No other database change: the dlib file format, names and `keep_samples` stay as they are.
- The enrol service writes the two files together: both to temporary names, then both renamed; if either embedding
  cannot be computed, nothing is written and the service fails with a message.

## People enrolled with dlib only

Decision: **they must be enrolled again; there is no dlib-only fallback.** With the switch on, a person who has no
SFace file is never named (their faces are unknown), and the node logs at start, as a warning, the names without an
SFace file and that they must be enrolled again; the same list is logged after each enrolment.

Why: an SFace feature needs the face picture, and the database keeps only the dlib embedding, so it cannot be
computed from what is stored. A silent fallback would leave exactly the people enrolled before the switch with the
look-alike risk the switch exists to remove, and nothing in the attendance log would show which rule a name came
from. Re-enrolment is one service call per person. Rejected: a dlib-only fallback with a warning in the log (the
warning is read once and the mixed security level stays); storing enrolment pictures (faces on disk, which the
project avoids; the owner could decide otherwise).

## The enrol service

- Request and response stay as they are (`string name` / `bool success`, `string message`): no interface change, so
  existing clients keep working.
- With the switch on, enrolment computes both embeddings from the same frame and the same face. The message says that
  both were stored. The closeness warning that exists today for dlib ("also close to <name>") is given for each
  embedder that finds another person within its tolerance, so the operator sees a look-alike at enrolment.
- With the switch off, nothing changes: no SFace file is written, and existing SFace files are left alone.

## Parameters and the naming rule

| parameter | default | meaning |
|---|---|---|
| `second_embedder` | `''` (off) | `'sface'` turns the AND on |
| `sface_tolerance` | 0.6725 | 1 minus cosine similarity; the S3 value matched to dlib's stranger share on LFW (D72); 0.6 is the stricter choice |
| `sface_model_path` | the image's model path | the ONNX file below |

The SHA-256 is a constant in the code, not a parameter, so it cannot be changed at launch.

Naming rule for one face: the candidates are the people within `match_tolerance` by dlib **and** within
`sface_tolerance` by SFace; the name is the candidate nearest by dlib; with no candidate the face is unknown. This is
the rule measured in E53 and E53b.

What the AND does to the vote: a face that passes dlib but fails SFace becomes unknown, so for that person the frame is
a **gap** (no sighting), not a not-live frame. The vote's `max_gap_s` (1.0 s) still ends a streak after a long gap. With
the tolerant streak (pull request #46) an unknown frame is neutral as well. Liveness is untouched.

Both settings are security-relevant: `second_embedder` and `sface_tolerance` change who is named.

## The model file

- File: `face_recognition_sface_2021dec.onnx`, 38 696 353 bytes, SHA-256
  `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` (the private copy used in S3 to S3c and E53b).
- Source: OpenCV Zoo, `models/face_recognition_sface/`, last changed in commit `ba91a3b91d00d76e86540d4013f944bd6b514e39`
  (stored there with Git LFS).
- Licence: **Apache 2.0**, from the `LICENSE` file in that folder (checked 2026-12-27). The repository is MIT. Shipping
  the file inside an image means keeping its licence text next to it and naming the source in the README.
- Where it lives: **downloaded at image build time** from a URL pinned to that commit, checked with `sha256sum -c` in
  the same `RUN` line (the build fails on a mismatch), and stored in the image under the package's model folder. It is
  not committed: the repository keeps files of this size out of git.
  - For a source install, `scripts/fetch_sface.sh` does the same download and check.
  - Rejected: a download at first start (the node would need network access, and a failure would show up live, not at build).
- Check at start: with the switch on, the node computes the SHA-256 of the file (38.7 MB, a fraction of a second) and
  **refuses to start** if the file is missing or the hash differs, with a message that names the expected hash. With
  the switch off the file is not opened.
  - Rejected: falling back to dlib alone. The owner turned the switch on for security, and a silent downgrade is worse than a clear failure.
- Loader: `cv2.FaceRecognizerSF.create(model, '')`, then `alignCrop` and `feature`.
  - `FaceRecognizerSF` first appears in OpenCV 4.5.4 (`modules/objdetect/include/opencv2/objdetect/face.hpp` exists at tag 4.5.4, not at 4.5.3).
  - Jazzy's system OpenCV is 4.6.0 and has the class (checked in `fa-dev`); Humble's (Ubuntu 22.04) is 4.5.4, not checked here, so the CI job on Humble must show it, so no new Python package is needed. This is still a new model dependency: the owner approves it.
- Alignment: five points (eyes, nose, mouth corners) taken from dlib's 68 landmarks, passed to `alignCrop` with the box.
  This is the alignment that was measured (S3). The dlib 5-point model and no alignment were tested in S3c and were
  not better (median 54.8 and 77.6 % against 74.0 % on `backlight_P0`).
- Time per face: **measured in S3, not in the pipeline**: 19.9 ms including the 68 landmarks, and 22.7 ms for
  `alignCrop` and `feature` alone in a second measurement (one 200 px face, median of 50, i5-4570, CPU only).
  - SFace runs in OpenCV's DNN module, not through dlib's BLAS, so OpenBLAS does not change it.
  - It adds to dlib's 22 ms (OpenBLAS) or 240 ms (reference BLAS) per face (D78), and the recognition node must be timed again with both.

## What the enrolled picture means

S3c (D88) showed that on the weak unit (`backlight_P0`) the enrolled picture matters more than the alignment:

| what changes | pass rate on `backlight_P0` |
|---|---|
| the alignment | median 54.8 to 77.6 % |
| the picture (five pictures, same alignment) | 66.2 to 97.7 % |

With one enrolment picture, as today, the AND is only as good as that picture in the light where people are seen. So:
- the enrol message reports both closeness warnings;
- the README tells the operator to enrol in the light and position of use;
- enrolment with several pictures (roadmap item 1) would help both embedders.

None of this is measured on a third person.

## Tests

Unit tests, with small fake embedders so that CI does not need the model:
- **Naming rule:**
  - both pass, the nearest by dlib wins;
  - dlib passes and SFace fails, the face is unknown;
  - SFace passes and dlib fails, the face is unknown.
- **Database:**
  - the subfolder is not loaded as a person;
  - a person without an SFace file is unknown with the switch on and is listed in the warning;
  - the two files are written together or not at all.
- **Enrol service:**
  - with the switch off nothing new is written;
  - with it on both files are written and both closeness warnings appear.
- **Parameters:** `sface_tolerance` outside (0, 2] is refused; `second_embedder` accepts only `''` and `'sface'`.
- **Model file (CI):**
  - with the switch on and the file missing, the node refuses to start with the expected message;
  - with a wrong hash (a small dummy file), it refuses with the hash message;
  - with the switch off, a missing file is ignored.
- **Golden values:** an equality test against stored real embeddings is not possible in git (no faces in the
  repository). Instead, a check outside CI compares the image's SFace features with the private S3 ones (at most 1e-5).

Cost per face: about 20 ms more in the recognition node plus one file read at start. There is no change to the liveness or
attendance nodes.

## Draft decision rule for the A clips (to be fixed by the reviewer in a later handoff)

- `unknown_A` (A not enrolled) is logged as P0 or P1 in 0 units at 10 fps and every frame under the AND.
- With A enrolled, `walk_past_A` and `far_upright_A` are logged under the AND within 1.0 s of dlib alone.
- With A enrolled, P0 and P1 clips are logged as A in 0 units.

If the rule holds, the owner gets a pull request with the switch off by default; if it does not, the proposal stops
and says which clause broke.
