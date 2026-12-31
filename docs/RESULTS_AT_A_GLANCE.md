# Results at a glance

One page for a first look. The longer guide is [evaluation_summary.md](evaluation_summary.md); every number below links
to the decision ([decisions.md](decisions.md)) or the log ([m0_baseline.md](benchmarks/m0_baseline.md)) where its method,
its rule and its full table are.

## What the system is

A ROS 2 pipeline (rclpy; CI on Humble, Jazzy and Lyrical) with three nodes:
- **detection and recognition:** an SSD face detector, then dlib 128-d embeddings matched to the nearest enrolled face
  within `match_tolerance` 0.6;
- **liveness:** two MiniFASNet models on crops around each face; faces under 85 px get no verdict;
- **attendance:** a time-based vote that logs a person to SQLite after at least 1.5 s of unbroken frames in which they
  are recognised and judged live (5 frames or more, mean liveness 0.6 or more).

## How it was measured

- **Offline replay.** Recorded clips are evaluated frame by frame with the pipeline's own code (`eval_clip`), and the
  vote is simulated at several frame rates. The clips show faces and stay private; their numbers are in the logs.
- **Rules before numbers.** Every experiment's question, pass rule and decision were committed to `decisions.md` before
  the run (over 100 entries, with an index at the top). A candidate that fails its rule is reported as failed.
- **Hardware.** Every time is on an i5-4570, CPU only. Nothing was measured on edge hardware.
- **People.** Two enrolled people: P0 (the author, 22 recordings) and P1 (3 recordings). P1 is a near look-alike of P0
  under dlib. Strangers are 5,715 public LFW still photos, not people at the camera.

## What works, with its conditions

| Result | Conditions | Source |
|---|---|---|
| 17 of 25 recordings of real people are logged in at least 95 % of 200 simulated runs (14 of 22 for P0, 3 of 3 for P1) | shipped vote, 4.8 frames per second | [log 7zzze](benchmarks/m0_baseline.md#7zzze-a-tolerant-streak-e55-and-q13-2026-12-27), [D89](decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer) |
| Five attack recordings (photos on a phone and an iPad, iPad replays with the device edge in view) give 0 log entries in every run at every rate | shipped vote, cooldown 0, our own devices only | [D89](decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer) |
| 36 of 5,715 LFW stranger photos fall within tolerance of one enrolled picture (63 per 10,000) | single photos, no vote, one enrolled person | [log 7t](benchmarks/m0_baseline.md#7t-strangers-from-lfw-against-1-2-and-3-enrolled-pictures-a9-e10-offline) |
| Detection takes about 4 ms per frame | `small` input, i5-4570, CPU only | [D17](decisions.md#d17-detector-input-an-optional-parameter-default-small-e15) |
| The pipeline processes about 4 frames per second with one face and under 2 with two | reference BLAS in the image; one embedding about 240 ms; i5-4570, CPU only | [D78](decisions.md#d78-which-blas-dlib-uses-and-openblas-in-a-throwaway-container-s2b-method-fixed-2026-12-18-before-any-run) |
| 191 unit tests pass; CI builds and tests on three ROS 2 distributions | no faces in the tests except Minivision's sample images | CI |

## What does not work

| Limit | Measured | Source |
|---|---|---|
| A screen replay that fills the picture passes liveness | 507 of 941 fake faces live; logged after about 11.5 s | [log 7p](benchmarks/m0_baseline.md#7p-the-full-frame-screen-can-the-existing-models-stop-it-b14-e9-e12), [D89](decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer) |
| A close iPad replay in a dark room passes | logged after about 10 s with either detector input. A synthetic test that scaled the frame down raised this stored replay from 37.8 to 97.8 % combined live at about 118 px, but that was an input artefact (the border fill of the scaled frame lifts every clip, real and replayed, E64), so it says nothing about replays at small widths; real replays at those widths are not recorded yet | [log 7zzg](benchmarks/m0_baseline.md#7zzg-the-two-dark-clips-a-real-close-screen-replay-in-a-dark-room-2026-12-17), [D106](decisions.md#d106-the-replay-at-the-same-width-e63-e64-offline-the-frozen-reading-of-replay_black_top_rollback_p0-the-joint-table-the-six-clips-of-2026-12-30-and-the-p1-session-method-fixed-2026-12-30-before-any-run-or-new-clip-is-looked-at-rules-by-the-reviewer-handoffs-38-and-38a) |
| Some real people are never logged | 6 of 22 P0 recordings (black tops below the face, a cardigan, a tilted head in one set-up, the real part of a photo-swap clip) are logged in at most 3 % of runs with either vote: liveness says not live too often. With the 17 logged recordings and the 2 below, 17 + 6 + 2 = 25. No region statistic of the frame explains it (E60). Three of the six are one person in one black T-shirt in one set-up over two sessions; on 2026-12-30 the same T-shirt at the same distance, with the face lower in the picture, passed, and on 2026-12-31, in daylight with the room lights off, it passed at the control's position and face brightness (V1SE 100 % in three clips); the light differs from the original evening session, so the case is not closed; the same code scores the original clip at 0.0 % again today (E67). In that session two tops with horizontal stripes failed the other liveness model (V2 live 2.2 and 20.6 %) and were not logged, while plain tops were; one person, one session, under test. No cause is claimed yet | [D55](decisions.md#d55-the-lens-clips-method-fixed-2026-12-17-before-any-lens-clip-is-evaluated), [D89](decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer), [D104](decisions.md#d104-why-are-real-people-judged-not-live-e60a-frames-in-words-e60-offline-features-and-the-frozen-reading-of-the-clothing-series-method-fixed-2026-12-29-before-any-run-or-new-clip-rules-by-the-reviewer) , [D105](decisions.md#d105-is-it-the-top-or-the-top-at-a-close-distance-e61-e61b-and-e62-offline-the-frozen-reading-of-the-rollback-clips-and-of-black_top_dim_p0-method-fixed-2026-12-30-before-any-run-or-new-clip-rules-by-the-reviewer-handoffs-37-and-37a), [D106](decisions.md#d106-the-replay-at-the-same-width-e63-e64-offline-the-frozen-reading-of-replay_black_top_rollback_p0-the-joint-table-the-six-clips-of-2026-12-30-and-the-p1-session-method-fixed-2026-12-30-before-any-run-or-new-clip-is-looked-at-rules-by-the-reviewer-handoffs-38-and-38a), [D107](decisions.md#d107-the-borderline-and-the-stripes-e65-e66-offline-the-v1se-crop-at-close-range-the-frozen-readings-of-the-same-day-control-pair-the-stripe-clips-and-the-p1-stripe-clip-method-fixed-2026-12-31-before-any-run-or-new-clip-is-looked-at-rules-by-the-reviewer-handoff-39), [D108](decisions.md#d108-the-same-day-control-pair-and-the-stripe-repeat-sets-a-and-b-of-d107-a-light-deviation-stated-before-any-clip-is-looked-at-method-fixed-2026-12-31-rules-by-the-reviewer-handoff-39-and-by-the-user), [D109](decisions.md#d109-the-evening-control-e67-e68-offline-the-post-hoc-stripe-contrast-the-frozen-readings-of-sets-d1-and-d2-method-fixed-2026-12-31-before-any-run-or-new-clip-is-looked-at-rules-by-the-reviewer-handoff-40) |
| Two real recordings are logged only sometimes | `lens_teal_weak_P0` in 79 % of runs (its liveness score sits at the line, E58; the tolerant vote of pull request #46 logs it in 97.5 %) and `real_dark_P0` in 35 % (the `small` detector misses the face; with `small_then_full` boxes 100 %) | [log 7zzze](benchmarks/m0_baseline.md#7zzze-a-tolerant-streak-e55-and-q13-2026-12-27), [D100](decisions.md#d100-is-the-flicker-the-combined-score-at-the-line-and-do-large-faces-matter-e58-method-fixed-2026-12-29-before-any-run-rules-by-the-reviewer) |
| Look-alikes at tolerance 0.6 | with only P1 enrolled, P0 was logged as P1 in 14 of 18 recordings; with only P0 enrolled, P1 as P0 in 2 of 3 | [log 7zzf](benchmarks/m0_baseline.md#7zzf-p1-the-second-person-enrolment-genuine-side-cross-test-and-enrolment-sources-2026-12-17) |
| Strangers match more often as the roster grows | a stranger photo is within 0.6 of someone in 4.9 % of cases with 10 enrolled and 13.7 % with 30 | [log 7zs](benchmarks/m0_baseline.md#7zs-should-match_tolerance-change-evidence-for-the-owner-d38-memo-2026-12-16) |
| The vote depends on the frame rate | a person walking in: 6.0 s at 4.8 frames per second, 16.0 s at every frame. The liveness verdict sits at the line and flips about 5 times a second. Candidate fix: a tolerant vote (pull request #46, not merged, off by default) | [D89](decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer), [D100](decisions.md#d100-is-the-flicker-the-combined-score-at-the-line-and-do-large-faces-matter-e58-method-fixed-2026-12-29-before-any-run-rules-by-the-reviewer) |
| Liveness depends on the surroundings of the face | in simulation, replacing them moved weak real clips by 40 to 77 points and opened the close replay | [log 7zp](benchmarks/m0_baseline.md#7zp-does-the-surroundings-of-the-face-alone-move-the-liveness-verdict-e26-surroundings-ablation-2026-12-16) |
| Enrolment has no access control | anyone on the ROS network can add or replace a person | README |

## What is not claimed

- **Not robust anti-spoofing.** Two replays pass (above).
- **Not for any lighting.** Tested lighting: a ceiling light at night, a desk lamp, a dimmed room and a window behind.
- **Not real time.** About 4 frames per second on that CPU. Faster figures (15.7 Hz with one face) come from an OpenBLAS
  build that is neither merged nor measured in the shipped image.
- **Not tested on many people.** Two enrolled people, one a near look-alike of the other.
- **Not unbiased.** The bias audit ran on a public benchmark (LFW still photos, apparent groups of 200 images or more)
  and flagged no group. That says nothing about people at a camera.
- **Not secure identification.** See the roster and look-alike numbers.

## What you can reproduce without the private clips

```bash
docker build -f docker/Dockerfile.dev -t fa-dev docker/
scripts/dev_container.sh
colcon build --symlink-install && source install/setup.bash
colcon test --packages-select face_attendance && colcon test-result --verbose
ros2 run face_attendance eval_clip run /clips/my_clip.mkv /clips/eval/my_clip
ros2 run face_attendance eval_clip summarize /clips/eval/my_clip --voter-fps 3,10,0
```

The first two lines run on the host, the rest inside the container; the last two need a recording of your own. Latency
is measured on the host with `scripts/bench_latency.sh <commit> <name> 3` on a bag of your own (method [D6](decisions.md#d6-how-latency-is-measured-a6-baseline-script)). The figures above come from private clips and private scripts; their
outputs are logged as numbers only.
