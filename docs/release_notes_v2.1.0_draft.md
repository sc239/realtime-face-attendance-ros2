# Release notes for `v2.1.0`: draft

**A draft, not published, and not an approval.** The tag, the release and the choice between the two variants are the
owner's. `v2.1.0-rc.2` stays a pre-release until then. Variant A needs pull requests #46, #49 and #48 merged, which
waits for the frozen hold-out and walk-in test ([D95](decisions.md#d95-the-frozen-test-of-the-tolerant-streak-on-new-clips-section-2-method-fixed-2026-12-27-before-any-of-the-clips-exists)) and the acceptance run ([D97](decisions.md#d97-the-acceptance-run-before-v210-a-checklist-and-a-summariser-2026-12-27-no-run)). Variant B is what
`main` holds today. Numbers are from the logs ([m0_baseline.md](benchmarks/m0_baseline.md)) and decisions
([decisions.md](decisions.md)); every time is on an Intel i5-4570, CPU only; nothing was measured on edge hardware.

## Common to both variants: changes since `v2.0`

### New
- **Offline evaluation (`eval_clip`).** Detection, recognition and liveness on every frame of a video or bag, one CSV
  per clip, and the attendance vote simulated at several frame rates; `rescore` re-runs only the liveness for
  experiments ([D9](decisions.md#d9-image-conditions-as-a-second-pass-over-the-recording-e5), [D10](decisions.md#d10-scoring-a-run-against-other-enrolled-people-e2), [D11](decisions.md#d11-a-per-model-liveness-diagnostic-e6)).
- **Latency benchmark (`scripts/bench_latency.sh`).** Builds any commit in a throwaway container, feeds a recorded bag
  at a fixed rate and checks that the node runs with the settings the run is named for ([D6](decisions.md#d6-how-latency-is-measured-a6-baseline-script), [D12](decisions.md#d12-benchmark-input-at-a-fixed-rate-e7)).
- **Time-based vote.** A person is logged after a recognised and live streak of at least 5 frames and 1.5 s with a
  mean liveness of at least 0.6. On a recorded iPad screen attack the old 5-frame vote passed 14 times at every frame;
  the time-based vote passes 0 times at 3, 6, 10, 15 and 30 fps ([D1](decisions.md#d1-time-based-vote-b8)).
- **No liveness verdict below 85 px** face width ([D7](decisions.md#d7-no-liveness-verdict-below-85-px-face-width-b5)).
- **Optional name reuse** (`identity_reuse_s`, off by default): 6.9 to 7.4 Hz instead of 4.7 to 4.9 Hz on a saturated
  10 Hz bag with one person in view; with two faces side by side it never starts ([D13](decisions.md#d13-re-identification-with-a-cached-name-a3-built-off-by-default), [D71](decisions.md#d71-identity_reuse_s-with-two-faces-in-view-s1-method-fixed-2026-12-18-before-any-run)).
- **Optional detector input** (`detector_input`, default `small`) ([D17](decisions.md#d17-detector-input-an-optional-parameter-default-small-e15)).

### Fixed
- **Start-up with torch 2.16 and later** (`v2.1.0-rc.2`): the liveness weights are re-saved in the zip format and load
  with `weights_only=True`; every tensor is identical ([D33](decisions.md#d33-re-save-the-liveness-weights-in-the-zip-format-and-load-them-with-weights_onlytrue)).

### CI and repository
- CI on Humble, Jazzy and Lyrical, each with a pinned and the latest torch; a weekly canary on the newest torch.
- ROS image pulls retry with mirrors; Markdown-only pull requests skip the builds ([D41](decisions.md#d41-ci-pulls-the-ros-image-with-retries-and-mirrors-markdown-only-pull-requests-skip-the-builds)).
- A check keeps face images and embeddings out of git ([D24](decisions.md#d24-the-old-face-embedding-in-the-history-stays-a-check-keeps-new-ones-out)).
- A decision log with an index (103 entries, each method fixed before its run), a results page
  ([RESULTS_AT_A_GLANCE.md](RESULTS_AT_A_GLANCE.md)) and a ranked roadmap.

### Limits (both variants; details in the README)
- A screen replay that fills the picture passes liveness (507 of 941 fake faces live) and logs the person; so does a
  close iPad replay in a dark room ([log 7p](benchmarks/m0_baseline.md#7p-the-full-frame-screen-can-the-existing-models-stop-it-b14-e9-e12), [log 7zzg](benchmarks/m0_baseline.md#7zzg-the-two-dark-clips-a-real-close-screen-replay-in-a-dark-room-2026-12-17)).
- Six of 22 recordings of the first person are never logged: liveness says not live too often (black tops below the
  face, a cardigan, a tilted head in one set-up). No vote fixes this ([D89](decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer)).
- Two real people, one a near look-alike of the other, are confused at the default tolerance 0.6 when only one is
  enrolled ([log 7zzf](benchmarks/m0_baseline.md#7zzf-p1-the-second-person-enrolment-genuine-side-cross-test-and-enrolment-sources-2026-12-17)). Stranger matches grow with the roster: 4.9 % with 10 enrolled, 13.7 % with 30 (LFW
  stills, no vote) ([log 7zs](benchmarks/m0_baseline.md#7zs-should-match_tolerance-change-evidence-for-the-owner-d38-memo-2026-12-16)).
- The enrol service has no access control.
- Tested on two people, one webcam at 640 by 480, one room.

## Variant A: with pull requests #46, #49 and #48

### Also new
- **Tolerant streak in the vote** (#46): `max_not_live_share` (X) and `max_not_live_run_s` (G, 0.5 s). A seen but not
  live frame no longer deletes the streak unless the not-live share of its last 1.5 s exceeds X or the not-live run
  lasts longer than G. Off by default (X 0.0).
- **OpenBLAS in both Docker images** (#49): dlib links OpenBLAS instead of the reference BLAS.
- **Acceptance-run summariser** (#48): `scripts/acceptance_summary.py` and an `IMAGE` choice in `dev_container.sh`.

### Measured effects (offline or in a throwaway container; in-sample)
- With X 0.20 and G 0.5 s, a person walking in is logged at 4.87 to 5.33 s at every tested rate (4.8, 10, 15.7 fps and
  every frame), against 6.0 s at 4.8 fps and 16.0 s at every frame with the shipped vote. The five attack recordings
  stay at 0 events and the cross test of the two people is unchanged ([D89](decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer)). The real flicker is the combined
  liveness score sitting at the line, frame by frame, while a replay's live frames come in runs ([D100](decisions.md#d100-is-the-flicker-the-combined-score-at-the-line-and-do-large-faces-matter-e58-method-fixed-2026-12-29-before-any-run-rules-by-the-reviewer)).
- With OpenBLAS one embedding takes 22.0 ms instead of 239.7 ms, and the pipeline processed 15.7 Hz with one face and
  9.5 to 10.1 Hz with two, in a throwaway container ([D78](decisions.md#d78-which-blas-dlib-uses-and-openblas-in-a-throwaway-container-s2b-method-fixed-2026-12-18-before-any-run), [D82](decisions.md#d82-the-operating-point-with-openblas-e52-method-fixed-2026-12-18-before-any-run)). Embeddings agree within 4.3e-7
  ([D98](decisions.md#d98-the-openblas-dockerfile-change-to-be-merged-only-together-with-46-a-branch-with-an-unmerged-pull-request-method-fixed-2026-12-27)). The shipped image itself is not yet measured.

### Before this variant ships
- **The owner's decision on the default of X.** #49 raises the processed rate, and with X off the shipped vote logs a
  person walking in later at higher rates (16.0 s at every frame). Either the default becomes X 0.20 (a change of a
  security-relevant default), or it stays 0.0 and these notes tell users to set `max_not_live_share: 0.2` with
  OpenBLAS.
- The frozen test of D95 on the three hold-out replays and the two walk-in clips, and the acceptance run (D97).
- With `detector_input: small_then_full` the tolerant vote logs the full-frame replay sooner (5.5 s instead of 11.5 s at
  high rates); do not combine the two ([D89](decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer)).

### Upgrade notes
- Rebuild the image (`docker build -f docker/Dockerfile.dev -t fa-dev docker/`) and check with `ldd` that dlib loads
  `libopenblas.so.0`; latency numbers measured before are no longer valid for the new image.
- No change to enrolled faces or the attendance database.

## Variant B: without pull requests #46, #49 and #48

What `main` holds today: the changes common to both variants, with the shipped vote, the reference BLAS (about 4 frames
per second with one face, under 2 with two) and no acceptance-run tooling.

### Known limitation specific to this variant
- **The vote depends on the frame rate.** One not-live frame deletes the streak, so people whose liveness flickers are
  logged later at higher rates (a person walking in: 6.0 s at 4.8 fps, 16.0 s at every frame). The vote was validated
  at about 4 to 5 frames per second, the rate of this image ([D89](decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer), [D100](decisions.md#d100-is-the-flicker-the-combined-score-at-the-line-and-do-large-faces-matter-e58-method-fixed-2026-12-29-before-any-run-rules-by-the-reviewer)).

### Upgrade notes
- From `v2.0`: no change to enrolled faces or the attendance database; new parameters keep the old behaviour unless
  set, except the time-based vote and the 85 px liveness gate, which are on by default.
- From `v2.1.0-rc.2`: no product code changed; documentation and CI only.
