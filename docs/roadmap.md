# Roadmap

## Ranked backlog (not built)

Ranked by expected benefit for cost, as of 2026-12-17 (D38 to D61). None of these changes v2.1. Each is judged with
rules fixed before the numbers, as in [D18](decisions.md#d18-how-the-liveness-experiments-e16-to-e18-are-run-and-judged).
Product code, defaults and security-relevant parameters are decided by the owner.

| Rank | Item | Evidence | Expected benefit | Cost | Risk | Who decides |
|---|---|---|---|---|---|---|
| 1 | `match_tolerance` 0.55 together with 5 pictures per person (items 1 and 5 merged, D47) | [D38](decisions.md#d38-should-match_tolerance-change-a-decision-memo-no-default-change): stranger images matching one of 30 enrolled people 13.7 % at 0.6, 3.2 % at 0.55 (LFW, single images, no vote); P0's first log-in time unchanged at 0.55 on all 14 recordings that log; [D47](decisions.md#d47-several-enrolment-pictures-against-the-tolerance-e35-offline-no-product-code): 5 pictures at 0.55 keep 99.9 % of clean genuine frames and no degraded level below 90 %, and the stranger share at 30 enrolled falls from 14.0 to 8.1 %; [D52](decisions.md#d52-how-to-combine-k-enrolment-pictures-e36-offline-no-product-code): at a 4 % stranger share, 5 pictures pass with the minimum, the mean of the two smallest or the centroid; [D56](decisions.md#d56-does-5-picture-enrolment-still-help-when-the-pictures-are-alike-e38-offline-no-product-code), [D57](decisions.md#d57-is-a-5-s-5-picture-enrolment-worse-than-todays-enrolment-in-the-same-window-e38b-analysis-only): not when the 5 pictures come from 5 s (worse than today's single picture in 4 of 6 windows); [D58](decisions.md#d58-p1-enrolment-and-evaluation-method-fixed-2026-12-17-before-any-p1-clip-is-run): two real people, each logged as the other at 0.6 when only the other is enrolled; at 0.55 one direction still fails (9 of 18 recordings), at 0.5 neither; on P1, 5 pictures spread over 18 s pass (100.0 / 99.7 %) | Fewer false matches and better genuine matches at once | One parameter plus enrolment of 5 frames spread over time and pose (enrol service, product code) | Two genuine people so far; one real stranger pair; strangers otherwise LFW stills | Owner |
| 2 | Head-turn challenge, as a sequence of 2 to 3 random turns | [D40](decisions.md#d40-can-a-prompted-head-turn-be-verified-at-our-frame-rate-e29-design-spike-no-product-code): a single 25 degree challenge passes the full-frame replay in 18.8 % of tries, two in a row in 2.7 %; real people were never measured doing a prompted sequence | The only item that can close the full-frame replay | Large: head pose per frame, a prompt, a new state in the vote, tests; prompted turns must be recorded first | Slower check-in; people who do not turn are not logged. Not for `v2.1.0` (reviewer's recommendation) | Owner (product code) |
| 3 | Lens clips: clothing, background and pose changed one at a time | Done ([D55](decisions.md#d55-the-lens-clips-method-fixed-2026-12-17-before-any-lens-clip-is-evaluated)): a teal top instead of a black one lifts the live share from 2.7 to 63.9 % in the same position; moving the chair to the centre does not help; `small` finds no face in the black-top clip; [D59](decisions.md#d59-is-it-the-colour-of-the-top-or-the-boundary-below-the-face-e39-synthetic-no-product-code): edges and texture below the face matter, not its darkness, and flattening them also helps the full-frame replay | n/a | n/a | n/a | Done |
| 4 | Detector: `small_then_full` as the default, or YuNet as a new mode | [D17](decisions.md#d17-detector-input-an-optional-parameter-default-small-e15), [D37](decisions.md#d37-which-stage-gives-out-first-under-degradation-detector-and-recogniser-tie-e27), [D45](decisions.md#d45-can-yunet-replace-the-detector-modes-e33-optional): YuNet finds 99.8 % of faces at dim1 against 64.3 % for `small`, but fails the fixed rule (a) by 1 to 2 frames in 1 200 (within noise) and rule (b) as amended in [D50](decisions.md#d50-rule-b-of-d45-amended-after-the-result-to-match-d17-reviewer-handoff-27) (27 / 59 / 68 / 108 / 157 events against 15 / 27 / 31 / 57 / 37) | Fewer missed people in poor light and with accessories | One parameter (`small_then_full`); a new mode and model file (YuNet), 18 to 20 ms per frame (i5-4570, CPU only) | The full-frame replay is logged sooner (`small_then_full`) or more often (YuNet) | Owner (default, new mode) |
| 5 | Several pictures per person | Merged into item 1 ([D47](decisions.md#d47-several-enrolment-pictures-against-the-tolerance-e35-offline-no-product-code)): more pictures alone add look-alikes (32.2 % at 0.6 and 30 enrolled with 5) | See item 1 | See item 1 | Not to be done without the stricter tolerance | Owner |
| 6 | Second liveness cue that does not depend on the surroundings | [D43](decisions.md#d43-which-of-the-two-liveness-models-carries-the-surroundings-dependence-e31): both shipped models depend on it and no combination rule helps; [D44](decisions.md#d44-a-second-liveness-cue-that-does-not-depend-on-the-surroundings-e32-survey-and-evaluation): two public models stop the replays but reject most real webcam faces; threshold-free, `mn3` is closed (AUC 0.784) and facenox (0.924) needs a hold-out test and fails on phone photos (0.661); [D53](decisions.md#d53-is-a-screen-replay-veto-from-facenox-feasible-in-sample-e37-no-hold-out-nothing-built): as a veto on the shipped liveness it is feasible in-sample, hold-out clips listed | Could let weak real scenes pass without opening the replay | Large: a model trained or tuned on webcam frames of many people and attack devices | Overfitting to our few attack clips | Owner, after data exist |
| 7 | Camera placement and clothing guidance | [D39](decisions.md#d39-do-the-weak-recordings-have-the-brightest-surroundings-e28-between-clip-test-of-h1), [D42](decisions.md#d42-which-part-of-the-near-head-band-carries-the-surroundings-effect-and-which-property-e30): no tested property of the surroundings explains the weak clips; one exploratory lead (brightness spread below the face) could not be tested on LFW and stays a hypothesis for the lens clips ([D46](decisions.md#d46-does-the-lead-below-the-face-replicate-on-lfw-e34-measurement-only)) ; clothing below the face matters ([D55](decisions.md#d55-the-lens-clips-method-fixed-2026-12-17-before-any-lens-clip-is-evaluated), one person, two clips) | A README sentence on clothing (added) | Small (README) | Advice without evidence | Lead engineer (docs), after item 3 |
| 7b | Liveness check at enrolment: report the liveness score, width and brightness of the enrolled face, warn below 0.5 | [D61](decisions.md#d61-roadmap-proposal-a-liveness-check-at-enrolment-docs-only-not-built): a real person can be enrolled and never logged with no message ([D55](decisions.md#d55-the-lens-clips-method-fixed-2026-12-17-before-any-lens-clip-is-evaluated), [D57](decisions.md#d57-is-a-5-s-5-picture-enrolment-worse-than-todays-enrolment-in-the-same-window-e38b-analysis-only), log 7zzc); the existing closeness warning fired for P1 ([D58](decisions.md#d58-p1-enrolment-and-evaluation-method-fixed-2026-12-17-before-any-p1-clip-is-run)) | The user learns at enrolment that the set-up does not work | Small to medium (enrol service, product code) | The warning is tested on two people only; a warning that fires for people who do get logged gets ignored | Owner |
| 8 | Autogain and grayworld for the detector | [D29](decisions.md#d29-normalising-the-frame-for-the-detector-only-e22-offline): negative, stopped; [D60](decisions.md#d60-the-two-dark-clips-method-fixed-2026-12-17-before-either-is-evaluated): a real close screen replay logs the person in a dark room, so no detector improvement for darkness (handoff 21, outcome B) | None measured | n/a | Autogain adds events on darkened attacks | Not to be done |
| 9 | Quality gates for dark and soft faces | [D28](decisions.md#d28-quality-gates-for-too-dark-and-too-soft-faces-e21-offline): negative | None measured | n/a | A grey or sharpness threshold cannot separate the replays from real faces in this data | Not to be done |

A cheap lead next to item 3: within one recording the live share falls and recovers in phases (`sweep_dim` 86 % to
1 % to 75 % between 5 and 30 s), while no image or box statistic separates live from not-live faces
([D23](decisions.md#d23-what-differs-between-live-and-not-live-faces-of-one-recording-e19-diagnostic)). Looking at
what the person does in those seconds costs nothing new to record.

### Item 1: method and cost (tolerance 0.55)

What changes: `match_tolerance` in `config/params.yaml` and the README, nothing else. Before the owner decides:
(a) the friend clips, scored by `impostor_time.py` at 0.6, 0.55 and 0.5: events of a false name with cooldown 0
at 3 fps, 10 fps and every frame, frames with a false name and the longest run, for A and P1 against P0 and for P0
against P1; (b) a second genuine person: P1's distances against the P1 set in the friend clips, as the share of
frames below each tolerance; (c) the stored runs of all P0 clips rescored at 0.55 with `eval_clip summarize
--match-tolerance 0.55`, against the shipped results (first-log delay at 3 and 10 fps, clips never logged). Rule to
fix before (a) to (c) run: 0.55 is proposed if no P0 or P1 clip goes from logged to not logged at 3 fps, and the
first-log delay grows by 1 s or less in the median. The cost is offline CPU (summaries only, no models) once the
clips exist. Risk: two people are still a small genuine sample; the README states it.

### Item 2: method and cost (head-turn challenge)

Idea: during the vote, prompt the person to turn their head left or right (random), and log only if the measured yaw
changes by about 25 degrees in that direction within 3 s while the identity and liveness hold. A replayed video
would have to turn the right way at the right time. Steps: (1) the E29 spike, offline: yaw from the 68-landmark pose
on `pose_grid_P0` and the sweep clips, its noise when the head is still, its range, and the delay at about 4.8 Hz.
The question is whether a 25 degree turn is detected within 3 s at a false-pass rate that can be stated. (2) If yes,
a branch: a challenge state in the vote, a prompt (a topic for the display and a line in the log), parameters off by
default, unit tests with recorded pose tracks. (3) Judged on new recordings: the full-frame replay (with and
without the attacker turning the device), and real people of different heights and distances. Cost: the spike is
offline CPU on existing clips; the branch is the largest item in this list and needs new recordings; the owner
decides on the product code. Risk: slower check-in, a person who does not follow the prompt, a screen video in which
the attacker moves the device to fake the turn.

## Later milestones

Camera calibration, replay regression tests in CI, a C++17 multi-face tracker with a Kalman filter, a C++ hot path and
6-DoF head pose ([issues](https://github.com/sc239/realtime-face-attendance-ros2/issues?q=label%3Amilestone)).
