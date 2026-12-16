# Roadmap

## v1.1 proposals for liveness (not built)

In order of value for cost. None of them changes v2.1; each one is judged with rules fixed before the numbers, as in
[D18](decisions.md#d18-how-the-liveness-experiments-e16-to-e18-are-run-and-judged).

| # | What | Why | Cost and needs |
|---|---|---|---|
| 1 | Three lens clips in the weak camera set-up, changing one of clothing, background and pose at a time | Separates the causes that change together in [log 7za](benchmarks/m0_baseline.md#7za-one-camera-set-up-no-face-found-low-liveness-e15-e13-2026-12-15); tests the scene hypothesis of [D21](decisions.md#d21-no-brightening-of-dark-crops-e18-rejected) | About 5 minutes of recording, then offline evaluation |
| 2 | Head-turn challenge: ask for a turn of the head and check the pose change during the vote | The only item that can close the full-frame screen replay (B14, [D16](decisions.md#d16-ship-v1-with-the-screen-replay-limitation-a-head-turn-challenge-comes-later)) | A branch; needs head pose and a user prompt |
| 3 | Moire or frequency cues on the face crop | Screens show patterns a camera picks up; offline and cheap to test | Needs a hold-out set, since the attack clips are few |
| 4 | Another anti-spoofing model | The two models used are from 2020; one other model was tried and rejected ([D14](decisions.md#d14-no-change-against-the-full-frame-screen-attack-yet-b14)) | Needs attack recordings from a second device to be judged |

A cheap lead next to item 1: within one recording the live share falls and recovers in phases (`sweep_dim` 86 % to
1 % to 75 % between 5 and 30 s), while no image or box statistic separates live from not-live faces
([D23](decisions.md#d23-what-differs-between-live-and-not-live-faces-of-one-recording-e19-diagnostic)). Looking at
what the person does in those seconds costs nothing new to record.

## Later milestones

Camera calibration, replay regression tests in CI, a C++17 multi-face tracker with a Kalman filter, a C++ hot path and
6-DoF head pose ([issues](https://github.com/sc239/realtime-face-attendance-ros2/issues?q=label%3Amilestone)).
