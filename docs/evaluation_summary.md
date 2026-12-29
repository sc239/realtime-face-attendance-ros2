# Evaluation summary

A short guide for a first-time reader: what the system does, how it was evaluated, what was found and what was
rejected. Every number links to the log ([docs/benchmarks/m0_baseline.md](benchmarks/m0_baseline.md)) or the decision
record ([docs/decisions.md](decisions.md)), where the method, the rule fixed before the run and the full tables are. A one-page version
with the limits and what is not claimed: [RESULTS_AT_A_GLANCE.md](RESULTS_AT_A_GLANCE.md).

## The system

A ROS 2 pipeline marks a person present when their face is recognised **and** judged live over an unbroken streak of at
least 1.5 s (5 frames, mean liveness at least 0.6).

```mermaid
flowchart LR
    cam["camera<br/>/camera/image_raw"] --> rec["face_recognition<br/>detector + dlib embeddings"]
    cam --> spoof["anti_spoofing<br/>MiniFASNet ensemble (2 models)"]
    rec -- "faces" --> spoof
    spoof -- "faces_verified" --> mgr["attendance_manager<br/>time-based vote + SQLite"]
    mgr -- "attendance_events" --> out(("subscribers"))
```

Recognition is the nearest enrolled embedding within a distance tolerance (default 0.6). Liveness is the mean "real"
probability of two small CNNs on crops around the face box; faces under 85 px get no verdict.

## How it was evaluated

- **Offline replay of recordings.** `eval_clip` runs the same detector, recogniser and liveness code on every frame of a
  recorded clip and stores per-frame results, so a change can be judged without a live session. The vote is then
  simulated at several frame rates (3 and 10 frames per second, every frame).
- **Rules fixed before runs.** Each experiment has a question, a pass rule and a decision written into
  `docs/decisions.md` and committed before any number is seen. A result that fails its rule is reported as a failure,
  even when the candidate looks attractive.
- **Controls and ablations.** Real recordings and attack recordings (photos and video replays on a phone and a tablet)
  are scored together; synthetic degradations (dim light, gamma, blur, compression, noise, colour casts) and
  surroundings ablations (replacing what is around the face) isolate one factor at a time.
- **Public data checks.** LFW photos are used as strangers for recognition margins and as a check that the liveness
  models are not simply biased against still photos.
- **Latency** is always stated with its hardware: i5-4570, CPU only.

## What was found

- **A screen that fills the camera picture can pass liveness.** In one tablet replay, 507 of 941 fake faces were judged
  live and the vote would have logged the person ([README](../README.md#known-limitation-a-screen-that-fills-the-picture)).
  Photos and replays with the device edge in view gave no log entries, except in a dark room: there a close tablet
  replay, lit by its own screen, logged the person in both detector modes ([D60](decisions.md#d60-the-two-dark-clips-method-fixed-2026-12-17-before-either-is-evaluated)).
- **Liveness depends on what surrounds the face.** In simulations, replacing the surroundings changed the verdict on
  weak real recordings by 40 to 77 points and opened a new hole on the close screen replay
  ([D36](decisions.md), log 7zp). The decisive pixels lie in the outer part of the crop, from about 0.5 box widths to
  the crop edge. Which property of the surroundings matters is not found: a lead from the clips (brightness spread below the
  face) could not be tested on LFW, which has no real pixels below the face; in three new clips of one person, changing
  only the top below the face (black to teal) raised the live share from 2.7 to 63.9 %, while moving the chair did not
  help (D55, one person, two clips). Synthetically, edges and texture below the face matter more than its darkness, and
  the change that helped the real person also helped a screen replay (D59).
- **Recognition margins grow with the roster.** At the default tolerance, a stranger photo is within tolerance of at
  least one of 10 enrolled people in 4.9 % of cases and of 30 in 13.7 %, on single LFW photos without the vote
  ([log 7zs](benchmarks/m0_baseline.md#7zs-should-match_tolerance-change-evidence-for-the-owner-d38-memo-2026-12-16)).
  With two real people at the camera, each was logged as the other at the default tolerance when only the other was
  enrolled; at 0.55 one direction still failed, at 0.5 neither ([D58](decisions.md#d58-p1-enrolment-and-evaluation-method-fixed-2026-12-17-before-any-p1-clip-is-run), one pair of people).
  The pair is a near look-alike rather than a sign that webcams pull everyone together (D63, D73). No tolerance and
  enrolment setting tested separated them while keeping both recognised (D65); offline, a cap on the mean match
  distance of the whole streak did (D64), but it failed under stress and was not adopted (D74).
- **Several pictures per person only help together with a stricter tolerance.** Offline, 5 enrolment pictures at
  tolerance 0.55 kept 99.9 % of clean genuine frames and cut the stranger share at 30 enrolled from 14.0 to 8.1 %;
  5 pictures at 0.6 raised it to 32.2 % (D47). How the 5 distances are combined matters less than having 5 (D52;
  [draft proposal](proposal_several_pictures.md), not built).
- **A second model as a veto against the full-frame replay is feasible in-sample only** (D53): it needs hold-out
  recordings before it means anything.
- **Under synthetic degradation, the detector and the recogniser give out at about the same level** (D37).

## What was rejected, and why

Each was judged by a rule fixed before the run; none passed, so the shipped defaults did not change.

| Idea | Why rejected |
|---|---|
| 1020 settings of thresholds, crops, model weights and vote means against the full-frame screen | none stopped it without breaking real recordings (D14) |
| Other anti-spoofing models (MiniFAS ONNX, anti-spoof-mn3, facenox) | each stops screen replays but rejects most real webcam faces or lets photos through (D14, D44, D48) |
| Larger or smaller face boxes, averaging over box sizes, brightening dark crops | they move real and fake faces together, or do not touch the weak recordings (D19 to D21) |
| One liveness model alone, or the maximum of the two | no rule passed all checks (D43) |
| YuNet as the detector | finds more faces, but the full-frame replay fires more often with it (D45) |
| A prompted head turn as a defence | not built; offline, the replay passed a single 25 degree challenge in 18.8 % of tries (D40) |
| A stricter vote (mean liveness 0.85 or the strict profile) as a preset | stops both screen replays, but a second real person was then never logged in one clip and logged only after 15 s in another (D62) |
| Brightening the region below the face | lifts the dark-top recordings but breaks strong real ones by up to 69 points (D68) |
| A lower liveness gate than 85 px | the first person is only 82 to 86 % live between 65 and 85 px (D67) |
| A cap on the mean match distance of a streak | separated the look-alike pair on one enrolment picture, but with other pictures real streaks reached 0.57 and 3 % of LFW look-alike streaks stayed under 0.50, so no cap value passed (D74) |
| A look-alike warning at enrolment with its own threshold | no threshold catches 90 % of confusable LFW pairs while warning for at most 5 % of all pairs (D75) |
| Requiring dlib and SFace to agree on a name | removes the look-alike confusion only where it also drops P0's lowest unit to 60 % or less; no cell of nine met the candidate rule (D84) |
| Enrolment jitter 10 instead of 1 | the weakest clip gained 1.0 point, `backlight_P0` lost 4.4, strangers within 0.6 doubled from 0.83 to 1.67 % (D86) |

## Limits

- Two people (the author and P1, three clips), one webcam at 640 by 480, one room, so no number is a general
  accuracy claim.
- Strangers are LFW still photos, not people at the camera.
- Surroundings results are simulations on recorded clips; a real plain wall is untested.
- No edge-hardware measurement; latency is on an i5-4570, CPU only.

## How to reproduce

```bash
docker build -f docker/Dockerfile.dev -t fa-dev docker/
scripts/dev_container.sh
colcon build --symlink-install && source install/setup.bash
colcon test --packages-select face_attendance && colcon test-result --verbose
ros2 run face_attendance eval_clip run /clips/my_clip.mkv /clips/eval/my_clip
ros2 run face_attendance eval_clip summarize /clips/eval/my_clip --voter-fps 3,10,0
```

The first two lines run on the host from a clone of the repository; the others inside the container, which mounts
`~/clips` at `/clips`.

The recordings show faces and are not public, so the numbers above are reproduced on your own clips; the steps are in
[docs/running-tests.md](running-tests.md).
