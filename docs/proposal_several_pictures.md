# Proposal: enrol five pictures per person and match at 0.55 (not built)

Status: proposal only, from E35 ([D47](decisions.md#d47-several-enrolment-pictures-against-the-tolerance-e35-offline-no-product-code),
[log 7zz](benchmarks/m0_baseline.md#7zz-several-enrolment-pictures-against-the-tolerance-e35-2026-12-17)). Changing the
enrol service and the `match_tolerance` default is the owner's decision, after the friend clips.

## Why

Today a person is enrolled from one camera frame and matched at distance 0.6. Offline, on single photos without the
vote (one genuine person, LFW strangers):

| | genuine clean frames | genuine degraded levels below 90 % (of 27) | stranger matches one of 30 enrolled |
|---|---|---|---|
| today: 1 picture, 0.6 | 98.7 % | 5 | 14.0 % |
| 1 picture, 0.55 | 94.2 % (one recording at 66 %) | 7 | 3.4 % |
| 5 pictures, 0.6 | 100.0 % | 0 | 32.2 % |
| **5 pictures, 0.55** | **99.9 %** (lowest recording 98.2 %) | **0** | **8.1 %** |

Neither half works alone: more pictures at 0.6 more than double the look-alikes, and 0.55 with one picture loses
genuine frames in backlight and with accessories. Together they improve both sides.

## What would change

1. **Enrol service** (`face_recognition_node.py`, `EnrollFace.srv`): collect 5 frames over about 5 s instead of one,
   each with exactly one face, at least 1 s apart, and ask the person to turn the head a little between them. Store
   them as rows of the existing `<name>.npy`; `FaceDatabase.add(..., keep_samples=True)` and the matching (minimum over
   a person's rows) already support this.
2. **Service response:** report how many frames were kept, and fail if fewer than 5 had exactly one face.
3. **Default:** `match_tolerance: 0.55` in `config/params.yaml` and the README, in the same release as item 1.
4. **Existing databases** keep working (one row per person) but get the weaker genuine side; the release notes would
   ask users to re-enrol.
5. **Tests:** enrolment of several frames, rejection of a frame with two faces, matching against the minimum.

## Before deciding

- The friend clips: a second genuine person enrolled the same way, and strangers at the camera scored with the vote
  (`impostor_time.py`, with the streak level).
- The rule of roadmap item 1, fixed before those runs: no P0 or P1 recording goes from logged to not logged at
  3 frames per second, and the first-log delay grows by 1 s or less in the median.

## Risks

- One genuine person and one webcam session so far.
- The strangers are LFW still photos enrolled from LFW still photos; webcam frames may sit differently.
- Enrolment takes about 5 s instead of one frame, and a person who does not move gives five similar pictures.
