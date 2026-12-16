# Roadmap

## Ranked backlog (not built)

Ranked by expected benefit for cost, as of 2026-12-16 (D37 to D39). None of these changes v2.1. Each is judged with
rules fixed before the numbers, as in [D18](decisions.md#d18-how-the-liveness-experiments-e16-to-e18-are-run-and-judged).
Product code, defaults and security-relevant parameters are decided by the owner.

| Rank | Item | Evidence | Expected benefit | Cost | Risk | Who decides |
|---|---|---|---|---|---|---|
| 1 | `match_tolerance` 0.55 instead of 0.6 | [D38](decisions.md#d38-should-match_tolerance-change-a-decision-memo-no-default-change): stranger images matching one of 30 enrolled people 13.7 % at 0.6, 3.2 % at 0.55 (LFW, single images) | About four times fewer false matches at every roster size | One parameter; the friend clips must run first (second genuine person, impostor over time) | One more failing degradation level (CRF 35, 93.2 to 83.5 %); deeper genuine loss where 0.6 already fails | Owner |
| 2 | Head-turn challenge | [D16](decisions.md#d16-ship-v1-with-the-screen-replay-limitation-a-head-turn-challenge-comes-later), [D26](decisions.md#d26-can-the-vote-alone-stop-the-full-frame-screen-replay-vote-operating-point-map-b14): the vote alone cannot stop the full-frame replay (54 % of its fake faces live) | The only item that can close the full-frame replay | Large: head pose per frame, a prompt to the user, a new state in the vote, tests. The E29 spike ([D40](decisions.md#d40-can-a-prompted-head-turn-be-verified-at-our-frame-rate-e29-design-spike-no-product-code)) shows that a single 25 degree challenge passes the replay in 18.8 % of tries, so recordings of prompted turns come first | Slower check-in; a person who does not turn is not logged; a replayed turning video defeats a fixed prompt, so the direction must be random | Owner (product code) |
| 3 | Second liveness cue that does not depend on the surroundings (moire or frequency cues, or another model) | [D36](decisions.md#d36-does-the-surroundings-of-the-face-alone-move-the-liveness-verdict-e26-surroundings-ablation): the context about 0.5 to 1 box width around the face decides both weak real faces and the close replay | Could let weak real scenes pass without opening the replay | Medium for an offline test; needs attack recordings from a second device as a hold-out | Overfitting to the few attack clips we have; one model from 2020 was already rejected ([D14](decisions.md#d14-no-change-against-the-full-frame-screen-attack-yet-b14)) | Owner, after an offline test |
| 4 | Lens clips: clothing, background and pose changed one at a time | [log 7za](benchmarks/m0_baseline.md#7za-one-camera-set-up-no-face-found-low-liveness-e15-e13-2026-12-15); [D39](decisions.md#d39-do-the-weak-recordings-have-the-brightest-surroundings-e28-between-clip-test-of-h1): surroundings brightness does not explain the weak clips | Separates the causes that change together in the weak set-up | Recorded by the owner; scripts ready (friend evaluation, lens step) | None; measurement only | Lead engineer (measurement) |
| 5 | `small_then_full` as the default detector input | [D37](decisions.md#d37-which-stage-gives-out-first-under-degradation-detector-and-recogniser-tie-e27): the detector fails first at mild dimming, gamma 1.6 and colour casts; [D17](decisions.md#d17-detector-input-an-optional-parameter-default-small-e15): the retry finds the missed faces | Fewer missed people in poor light and with accessories | One parameter; about 17 to 20 ms more on frames where the second pass runs (i5-4570, CPU only) | The full-frame replay was logged sooner (5.6 s instead of 11.6 s at 10 fps) | Owner (default) |
| 6 | Several pictures per person | [D15](decisions.md#d15-several-enrolled-pictures-per-person-a9-not-used-by-the-node-yet): each extra picture adds about as many look-alikes | Better genuine matches in harsh light | Small (the database supports it) | More false matches; would need the D38 tolerance first | Owner |
| 7 | Exposure and backlight guidance, or camera controls | [D39](decisions.md#d39-do-the-weak-recordings-have-the-brightest-surroundings-e28-between-clip-test-of-h1): H1 not supported; the backlight clips are 99.9 to 100 % live | Unclear on present evidence | Small (README) to medium (camera controls) | Advice without evidence | Lead engineer (docs) |
| 8 | Autogain and grayworld for the detector | [D29](decisions.md#d29-normalising-the-frame-for-the-detector-only-e22-offline): negative, stopped | None measured | n/a | Autogain adds events on darkened attacks | Not to be done |
| 9 | Quality gates for dark and soft faces | [D28](decisions.md#d28-quality-gates-for-too-dark-and-too-soft-faces-e21-offline): negative | None measured | n/a | A grey or sharpness threshold cannot separate the replays from real faces in this data | Not to be done |

A cheap lead next to item 4: within one recording the live share falls and recovers in phases (`sweep_dim` 86 % to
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
