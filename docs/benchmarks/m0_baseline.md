# M0 baseline measurements

Every number measured during M0 (milestone #2), by hand: `ros2 topic hz`, `ros2 topic delay`, the nodes'
own timing logs, `docker stats`, `ros2 bag info` and counted attempts. Single person, single camera, single
machine: these describe this setup, not general accuracy. M1 (#3) replaces the hand measurements with a script.

Commits: sections 4 to 7e ran with repo HEAD `ef2bf50` and no uncommitted package changes; its package code is
identical to `c34cec1` (v2.0 merge), `ef2bf50` only changed CI. Section 3 ran on `4ef8e1e` (and `8626cc3` for
the enroll test). Section 7f ran on the `m0-baseline` branch; the exact commit was not noted, but the replay
shows the no-images warning added in `f484030`, so it was that commit or later. All runs used the dev container from
`docker/Dockerfile.dev` (ROS 2 Jazzy). Recordings, bags and echo logs named below stay on the test machine
(they show my face), not in the repo.

## 1. Setup

| Item | Value |
|---|---|
| Processing machine | Intel Core i5-4570 (4 cores, 3.2 GHz, 2013), 7 GB RAM, AMD Radeon R7 370 (unused, CPU only) |
| OS / ROS | Ubuntu 26.04 host, Docker `osrf/ros:jazzy-desktop` (ROS 2 Jazzy) |
| Camera machine | Windows 10 laptop, Intel Core i5-5200U (2 cores, 2.2 GHz), 12 GB RAM |
| Camera | "HD WebCam" (USB 04f2:b520), 640x480 @ 30 fps, YUYV |
| Parameters | liveness_threshold 0.5, match_tolerance 0.6, detector_confidence 0.6, min_consecutive_frames 5, cooldown_s 300, process_every_n_frames 1 |

## 2. Earlier reference numbers (before M0)

| Item | Value | Conditions |
|---|---|---|
| Unit tests | 30 passed | CI: Humble + Jazzy containers, ~2 min per job |
| Detection + liveness, v1 code | 76.5 ms/frame | 2-core cloud CPU, not this machine |
| Detection + liveness, v2 code | 17.3 ms/frame | same 2-core cloud CPU |
| Liveness score, v1 vs v2 | T1 0.9948 vs 0.9936, F1 0.0723 vs 0.0723, F2 0.1936 vs 0.1813 | same images, same labels |

## 3. Replay test (image_publisher, no camera)

Run on 2026-12-11 with `replay.launch.py` (branch `m0-baseline`, 4ef8e1e), Docker Jazzy, no viewer. Each image is 480x640 (portrait), published at 10 Hz. Only my face is enrolled, so "unknown" is the correct identity for all three.

| Image | Face width | Identity (match distance) | Liveness | is_live | Correct? |
|---|---|---|---|---|---|
| T1 (real) | 207 px | unknown (0.748) | 0.995 | True | yes |
| F1 (spoof) | 223 px | unknown (0.701) | 0.072 | False | yes |
| F2 (spoof) | 252 px | unknown (0.734) | 0.194 | False | yes |

Results are deterministic: the same image gives exactly the same numbers on every run.

| Speed (steady state, one pipeline) | Value |
|---|---|
| Recognition (detection + dlib embedding) | 3.4-3.9 FPS, 255-290 ms/frame |
| Anti-spoofing | usually 3.0-4.0 FPS, 190-265 ms/frame; some 5 s windows drop to 1.7-2.4 FPS, 400-560 ms |

The same image every frame still gives varying anti-spoofing times, so the variation comes from CPU contention between the nodes, not from the input (newest-frame processing and thread limits, #3).

Pitfall seen: a second launch left running in another terminal doubled the CPU load (anti-spoofing fell to 0.6-1.1 FPS) and mixed the two images on `/camera/image_raw`, so the synchronizer can pair boxes from one image with the other. Check `ps` for leftover nodes before each run.

Enroll on T1 and attendance event (2026-12-12, `8626cc3`, `replay.launch.py data_dir:=/tmp/fa_test`, fresh
container, nothing else running): enrollment succeeded, one event `t1_test` with liveness 0.9948, logged 3.2 s
after the enroll call (node log times). Faces and database were written only under `/tmp/fa_test`.

Not measured yet: `process_every_n_frames 3`, `view:=true` against `false`.

## 4. Stream (Windows to Linux)

| Item | Value |
|---|---|
| Network | Wi-Fi, ping RTT avg 43 ms (min 23, max 79), 0% loss |
| Encode (Windows ffmpeg) | H.264 ultrafast, yuv420p, 640x480 @ 30 fps, ~1.53 Mbit/s, speed 1.01x |
| Encode drops | 3 of ~11,600 frames in 6.5 min (~0.03%) |
| Windows ffmpeg CPU | 4-7 % |
| Decode (Linux ffmpeg to /dev/video10) | 30 fps, speed 1.03-1.04x |
| Corrupt UDP packets | 1 in ~2.5 min |
| Linux ffmpeg CPU / RAM | 8-12 % / 165 MB |
| Stream delay, glass to ffplay (stopwatch photo) | not measured |

## 5. Live pipeline speed (webcam stream, inside ROS)

Run 1 conditions: stream 30 fps into /dev/video10, `view:=true` (one rqt_image_view window, rendering
on CPU, switched between /camera/image_raw and debug_image), nobody enrolled, one face (me) in frame.

| Item | How | Value |
|---|---|---|
| Camera input rate | `ros2 topic hz /camera/image_raw` | 7.2-12.5 Hz (settled ~7.5), gaps up to 1.57 s (stream sends 30 fps) |
| Recognition output rate | `ros2 topic hz /face_attendance/faces` | ~3.5 Hz (3.46-3.76), gaps 0.26-0.34 s, very steady |
| Final output rate | `ros2 topic hz /face_attendance/faces_verified` | ~2.3 Hz (1.6-3.5), gaps up to 1.11 s |
| Processing delay | `ros2 topic delay /face_attendance/faces_verified` | mean ~1.2-1.5 s (settled 1.46 s), max 4.2 s, std dev ~1.2 s; first samples ~3.4 s (startup) |
| Recognition time | launch log | ~285 ms/frame (272-295), 3.2-3.5 FPS, steady |
| Anti-spoofing time | launch log | ~450 ms/frame (344-594), 1.6-2.7 FPS, very variable |
| Container CPU / RAM | `docker stats fa` | 354 % of 400 % (all 4 cores nearly full) / 899 MiB (12 %), 106 processes/threads |
| Total delay, glass to debug_image (stopwatch photo) | | not measured |
| `view:=false` (no viewer), run 2 | see below | ~5 Hz in / delay ~0.4-0.5 s / CPU 343-355 % / RAM ~810 MiB |
| `process_every_n_frames 3` | | not measured |

Observations, run 1:
- Pipeline works live: debug_image shows a box on my face, "unknown" (not enrolled yet) with liveness ~0.95.
- debug_image visibly lags the raw camera view.
- Only 7-12 of 30 fps reach ROS: the CPU is saturated (pipeline + ffmpeg decode + viewer drawing on CPU).
- Delay (~1.4 s mean, up to 4.2 s) is much larger than the processing time (~0.3-0.5 s): frames wait in
  queues (anti-spoofing sync queue_size=30, recognition queue) and old frames get processed instead of
  the newest one. Candidate M1 fix: keep only the newest frame, limit PyTorch/OpenCV threads.
- `ros2 topic delay` min of 0.01 s is not a meaningful processing time; use mean and max.
- Anti-spoofing live (~450 ms) is far slower than on still images earlier (110-572 ms, 17 ms for
  detection + liveness on the cloud CPU): the 2 MiniFASNet models compete with dlib, OpenCV and
  ffmpeg for 4 cores. Its time swings a lot; recognition (single-threaded dlib) stays steady.

### Run 2: `view:=false`, otherwise same as run 1

| Item | Value |
|---|---|
| /camera/image_raw | 4.4-5.8 Hz (two tries, ~5.5 Hz settled), gaps up to 1.4 s |
| /face_attendance/faces_verified | 16 Hz falling to 8.4 Hz, gaps of 0.000 s: backlog being flushed after the restart, not a steady rate |
| `ros2 topic delay` faces_verified | first sample 4.2 s (startup), then mean settled 0.35-0.5 s, max 4.2 s |
| Recognition time (log) | mostly 276-305 ms (3.0-3.6 FPS), sometimes 151-173 ms (5.4-5.6 FPS) |
| Anti-spoofing time (log) | 180-564 ms (1.8-4.6 FPS) |
| docker stats (3 samples) | CPU 343-355 %, RAM 809-811 MiB, 78 PIDs (106 with viewer) |

Run 1 vs run 2:
- Removing the viewer saved ~90 MiB RAM and 28 threads, but CPU stayed at ~350 %: the viewer is not the
  main CPU cost, the pipeline itself is.
- Mean delay was lower (~0.45 s vs ~1.4 s), but the camera input rate was also lower (~5 vs ~7.5 Hz) and
  each measurement only ran 15-60 s, so this is not a clean comparison.
- Short `ros2 topic hz` windows right after a restart are distorted by queue flushing (rates above the
  input rate, zero-length gaps). For M1: warm up 30 s, then measure 60 s, ideally with a script on a
  recorded bag so every run sees the same frames.

## 6. Live accuracy (count attempts, don't estimate)

First live check (run 3, `view:=true`):
- Enrollment via `/face_attendance/enroll_face` {name: 'P0'}: success ("Enrolled "P0".").
- Box turned green with my name; attendance event fired: identity P0, liveness_score 0.9938.
- Phone photo of me: red box, "SPOOF" (qualitative, not counted yet).

Tests with `cooldown_s 0.0`, sitting close to the camera (normal desk distance), daylight.

| Test | Attempts | Correct | Notes |
|---|---|---|---|
| Me, normal light: recognized and logged | 10 | 10 | event ~1 s after sitting down (rough, by eye) |
| Me, low light | see 7e | | measured as a sweep instead of counted attempts |
| Me, side face | not counted | | shown as "unknown" at any distance (recognition, not liveness) |
| Me at ~1 m from the camera | not counted | | red box "SPOOF": real face rejected as spoof at distance |
| Phone photo spoof: rejected (no event) | 10 | 10 | 0 events in 10 tries |
| Printed photo spoof | not tested yet | | |
| Unknown person (live) stays "unknown" | not tested yet | | |
| Two faces in frame | not tested yet | | |
| Phone screen replay (video of me) | not tested yet | | |
| Cooldown: no duplicate event (`cooldown_s` 300.0, confirmed with `ros2 param get`) | 1 run | pass | 2 events in total, 365 s apart (00:18:43 and 00:24:48 local), liveness 0.946 and 0.957. Nothing logged in between, while I left and returned to the frame (return times were not written down). Second event after the 300 s cooldown expired |

## 7. Scores (`ros2 topic echo /face_attendance/faces_verified --field faces`)

20 s per condition, 26 complete messages each (files: real.txt, spoof.txt). Single session, one person,
one phone, normal daylight. Box width: real ~157-167 px, phone photo ~235-263 px (phone held closer).

| Item | Median | Range | Per-frame result |
|---|---|---|---|
| liveness_score, real me | 0.9936 | 0.9668-0.9980 | 26/26 live |
| liveness_score, phone photo spoof | 0.00004 | 0.000003-0.0132 | 26/26 spoof |
| match_distance, me | 0.255 | 0.214-0.308 | 26/26 "P0" |
| match_distance, phone photo of me | 0.364 | 0.343-0.538 | 26/26 "P0" |
| match_distance, unknown person | 0.70-0.75 | | from the T1/F1/F2 replay images (section 3), not a live person |

Findings:
- Liveness separates real and spoof by a wide margin in this test: lowest real 0.967 vs highest spoof
  0.013, so the 0.5 threshold sits far from both. Only one phone, one light setting, 26 frames each:
  not a general accuracy claim.
- Recognition alone is fooled by the photo (identified as "P0", distance 0.34-0.54, under the 0.6
  tolerance). Only the anti-spoofing step stops it: this is exactly why the liveness check exists.
- The photo's highest distance (0.538) is close to the 0.6 tolerance; an unknown person's distance will
  show how much margin the tolerance really has.

## 7b. Distance sweep (leaning back in the chair and coming back up, ~90 s)

File: distance.txt (185 messages, ~2 Hz), bag: ~/bags/distance_01 (camera + faces_verified).
Face width in pixels is the distance proxy (bigger = closer). For reference, normal desk distance in the
earlier score test gave ~157-167 px.

| Face width | Frames | Judged live | Liveness median | Liveness range | Match distance median |
|---|---|---|---|---|---|
| 115-140 px | 32 | 32/32 (100 %) | 0.985 | 0.916-0.999 | 0.34 |
| 105-115 px | 23 | 23/23 (100 %) | 0.774 | 0.566-0.988 | 0.34 |
| 95-105 px | 56 | 26/56 (46 %) | 0.492 | 0.360-0.943 | 0.34 |
| 85-95 px | 62 | 15/62 (24 %) | 0.440 | 0.107-0.714 | 0.35 |
| 75-85 px | 12 | 0/12 (0 %) | 0.184 | 0.114-0.379 | 0.34 |

Findings:
- Recognition holds over the whole sweep: always "P0", match distance max 0.49 (tolerance 0.6).
- Liveness is the stage that fails with distance: reliable down to ~105 px face width, about a coin flip
  at ~95-105 px, mostly rejected below ~95 px, always rejected below ~85 px. This is the "SPOOF at ~1 m"
  seen by eye.
- Since attendance needs 5 live frames in a row, events stop well before 50 % per-frame liveness:
  in practice the working range ends around 105-110 px face width with this camera and stream.
- Confounds: leaning back also tilts the head and changes the light on the face; the face also loses
  fine texture through the 640x480 H.264 stream, which the liveness model relies on. Face width was not
  converted to metres (camera field of view not measured).

## 7c. Compression A/B on one recording (does the H.264 stream cause the far-distance SPOOF?)

Method: one 60 s sweep recorded on Windows losslessly (x264 -qp 0, yuv422p, 640x480@30, 1801 frames,
no drops). A copy was re-encoded with the live stream settings (x264 ultrafast, zerolatency, g 30,
yuv420p, ~1.34 Mbit/s vs ~1.5 live). Each file was looped into /dev/video10 and the pipeline run with
view:=false; faces_verified echoed for 130 s (~2 loops). Same motion, light and pose in both runs.
Pipeline speed similar in both (recognition ~3.3-3.7 FPS, anti-spoofing ~1.4-2.0 FPS).

| Face width | Lossless: live (median) | Stream-quality copy: live (median) | Earlier live sweep (7b) |
|---|---|---|---|
| 140-175 px | 33/33, 100 % (0.970) | 30/30, 100 % (0.986) | not reached |
| 115-140 px | 62/62, 100 % (0.940) | 57/57, 100 % (0.973) | 100 % (0.985) |
| 105-115 px | 20/26, 77 % (0.611) | 31/33, 94 % (0.629) | 100 % (0.774) |
| 95-105 px | 56/56, 100 % (0.621) | 58/58, 100 % (0.697) | 46 % (0.492) |
| 85-95 px | 47/55, 85 % (0.554) | 53/54, 98 % (0.597) | 24 % (0.440) |
| 80-85 px | none | 7/8, 88 % (0.553) | 0 % at 75-85 (0.184) |

Recognition: always "P0", match distance max 0.42 (lossless) / 0.40 (stream).

Findings:
- Compression is NOT the cause. The stream-quality copy is as good as lossless, slightly better
  (differences are within noise of a few frames).
- Distance does shrink the margin: median liveness falls from ~0.97 close up to ~0.55-0.70 at
  85-105 px, just above the 0.5 threshold, in both versions.
- The earlier live sweep (7b) failed at the same widths that pass here, so its failures came from
  conditions of that session, most likely head tilt while leaning back and/or different light, not from
  the encoding. With a thin margin, small changes in pose or light flip the decision.
- Not yet isolated: live Wi-Fi path (packet loss/corruption) vs offline re-encode. Unlikely to matter
  (1 corrupt packet in ~2.5 min measured earlier).

## 7d. Head-tilt sweep (lossless, chin up ~20 deg)

Recording: 60 s lossless, same light as 7c. First ~35 s leaning back in the chair with the chin tilted
up, then rolling the chair back and coming forward (head still tilted). Replayed with view:=false,
130 s echo (~2 loops, 300 messages). Speed: recognition ~3.4-3.7 FPS, anti-spoofing ~1.3-1.8 FPS.

| Face width | Tilted: judged live (median) | Upright, same light (7c lossless) |
|---|---|---|
| 140-175 px | 5/45, 11 % (0.358) | 100 % (0.970) |
| 115-140 px | 15/66, 23 % (0.365) | 100 % (0.940) |
| 105-115 px | 13/40, 32 % (0.464) | 77 % (0.611) |
| 95-105 px | 13/55, 24 % (0.393) | 100 % (0.621) |
| 85-95 px | 0/11, 0 % (0.188) | 85 % (0.554) |

Other numbers: 83 of 300 messages had no face at all (detector lost the tilted face, both loops at
the same part of the clip). Identity still always "P0", but match distance went up to 0.55
(tolerance 0.6; upright max was 0.42).

Findings:
- UPDATE (log 7h): pose_grid_P0 (chin up, chin down, left, right) did NOT reproduce this, so the claim below is unproven and the cause of this clip is open. Original text: head pose is a strong cause on its own: with the chin up, a real face is mostly called SPOOF even
  close up (11 % live at 140-175 px vs 100 % upright). Distance is not needed to make it fail.
- This explains the earlier live sweep (7b) well: leaning back naturally tilts the head.
- Tilt also hurts detection (28 % of messages empty) and pushes recognition near its tolerance.
- Lighting is not tested by this run (pose dominates). Still needs the dim-light upright sweep.

## 7e. Dim-light sweep (lossless, head upright)

Recording: 60 s lossless, room dimmed, head upright, same kind of lean/roll motion. Replayed with
view:=false, 130 s echo (449 messages). Speed with a face: recognition ~3.4-3.8 FPS, anti-spoofing
~1.7-2.1 FPS. While no face was found the meters read up to 16 FPS / 6 ms (the meter averages frames with and without faces; fix tracked in #3).

| Face width | Dim: judged live (median) | Upright, normal light (7c lossless) |
|---|---|---|
| 140-185 px | 38/44, 86 % (0.850) | 100 % (0.970) |
| 115-140 px | 59/108, 55 % (0.631) | 100 % (0.940) |
| 105-115 px | 14/14, 100 % (0.759) | 77 % (0.611) |
| 95-105 px | 15/19, 79 % (0.662) | 100 % (0.621) |
| 85-95 px | 24/28, 86 % (0.649) | 85 % (0.554) |
| 75-85 px | 1/19, 5 % (0.274) | not reached |

Other numbers: 217 of 449 messages (48 %) had no face detected, mostly at desk distance (normal light:
0). Identity "P0" 230 times, "unknown" twice (match 0.74); P0 match distance up to 0.53.

Findings:
- Dim light mainly breaks detection: about half the time no face is found at all. That alone would
  delay or block attendance events.
- Liveness is hurt only in parts: most widths stay 79-100 % live, but one stretch of the clip at
  ~125-140 px reads very low (0.04-0.4) in both loops, which pulls 115-140 px down to 55 %. Likely a
  moment of shadow or pose in the recording; not explained yet.
- Below ~85 px liveness fails (5 %), consistent with the "too far" limit.
- Recognition margin shrinks in dim light (2 unknowns, max match 0.53).

Overall from 7b-7e: head pose is the strongest cause of real faces being called SPOOF; dim light
mainly costs detections; compression does not matter; distance thins the margin and fails below
~85 px.

Sampling note for 7b-7e: the pipeline is slower than the camera, so each run analysed only about
2.3 of the 30 frames per second (~8 %, ~140 frames per 60 s loop) and drops the rest by design.
130 s of echo covers each part of the clip about twice, so every distance/pose is sampled, but which
exact frames are picked differs from run to run. The large effects (e.g. 11 % vs 100 %) are far
beyond that noise; differences of a few percentage points are not. For exact, repeatable numbers,
M1 (#3) adds an offline evaluation that processes every frame of a recording in lock-step.

## 7f. 60 s rosbag (live webcam stream, `view:=true`)

Recorded 2026-12-12 at 00:57:16 local (23:57:16 UTC) with `ros2 bag record -o /bags/m0_live_60s /camera/image_raw /face_attendance/faces /face_attendance/faces_verified`. Script: sit 0 to 15 s, phone photo of my face 15 to 30 s, leave the frame 30 to 40 s, come back 40 to 60 s (timing by hand, about 5 s off).

| Item | Value |
|---|---|
| Duration | 57.6 s (the record command needs a moment to start) |
| Size | 1.4 GiB (mcap), kept on the local machine, not in git |
| `/camera/image_raw` | 1656 messages, about 28.7 Hz (stream is 30 fps) |
| `/face_attendance/faces` | 277 messages |
| `/face_attendance/faces_verified` | 245 messages (32 fewer than `faces`, about 12 %: anti-spoofing, the slower node, skips frames) |
| `/face_attendance/attendance_events` | not recorded in this bag |

What the bag shows (`faces_verified` in 5 s steps; "live" and "spoof" count faces judged live or not live):

| Seconds | Messages | Empty | Live | Spoof | Liveness range | Phase |
|---|---|---|---|---|---|---|
| 0-5 | 18 | 0 | 18 | 0 | 0.82-0.99 | sitting |
| 5-10 | 10 | 0 | 10 | 0 | 0.63-0.96 | sitting |
| 10-15 | 15 | 0 | 15 | 0 | 0.88-1.00 | sitting |
| 15-20 | 7 | 0 | 5 | 4 | 0.00-1.00 | photo raised |
| 20-25 | 11 | 0 | 2 | 17 | 0.00-0.51 | phone photo |
| 25-30 | 15 | 0 | 0 | 15 | 0.00-0.00 | phone photo |
| 30-35 | 40 | 36 | 0 | 8 | 0.00-0.37 | leaving |
| 35-40 | 57 | 57 | 0 | 0 | - | away |
| 40-45 | 38 | 36 | 2 | 0 | 0.62-0.69 | coming back |
| 45-50 | 10 | 0 | 4 | 6 | 0.03-0.72 | sitting down |
| 50-55 | 13 | 0 | 12 | 1 | 0.39-0.84 | sitting |
| 55-60 | 11 | 0 | 11 | 0 | 0.62-0.94 | sitting |

Findings:
- Phone photo: from 25 s on every face is spoof with liveness 0.00 (15 of 15), and the photo is still recognised as "P0", so liveness is what stops it. Over 20 to 30 s: 32 spoof against 2 live. The two live frames (liveness up to 0.51) are at the moment the photo came up; a vote of 5 live frames in a row does not fire on 2 isolated frames.
- Real face, first 15 s: 43 of 43 frames live, but the lowest liveness is 0.63, not far above the 0.5 threshold.
- Coming back: 6 of 10 frames in the 45 to 50 s step were judged spoof (liveness down to 0.03) while sitting down and moving; stable live only from about 50 s. This is the pose and movement effect from 7d (planned fixes: a "too far" rule in #3, head-pose gating with tracking in #6), seen live.
- Some frames in the first 5 s and while leaving or returning were labelled "unknown" (a partly visible face), not counted.
- Message rate: about 11 per second with nobody in front of the camera against about 3 per second with a face.
- Events in the live run: the three events printed by the echo terminal (01:02:12, 01:07:15 and 01:12:27 local) all fall after the bag ended, so they say nothing about the recording. The echo was probably started later. The events topic was not in the bag (`scripts/record_bag.sh` now records it).

Replay check (2026-12-12, about 01:39 local): the pipeline was started without a webcam and `ros2 bag play /bags/m0_live_60s --topics /camera/image_raw` fed the recorded images (rqt_image_view showed boxes). Result:
- One attendance event, "Marked present: P0 (liveness 0.98)". Its stamp is 1797033439.5, which is 3.4 s into the original recording, so the event carries the time of the recorded frame, not the wall clock. It fired about 6 s after playback began, because the first frames were slow while the models warmed up (0.0 FPS, 813 ms recognition, 2211 ms anti-spoofing in the first window).
- No second event when I came back at about 40 s (cooldown 300 s).
- Speed in the replay matches the live runs: 3.3 to 3.7 FPS (about 265 to 300 ms) recognition with a face in frame, 20 FPS and above with nobody in frame.
- A camera warning appeared about 6 s after the bag finished (the line was cut off in the paste), most likely the no-images watchdog (B2) firing.
- The replay writes "present" records into the same `attendance.db` with the old frame times. Clear the database before real use or demos.
- Replaying is not deterministic frame for frame: the pipeline picks different frames each time (the M1 offline evaluation, #3, will fix this).

## 7g. Offline evaluation (A6, `eval_clip`, every frame of each clip)

Run on 2026-12-12, commit `3ceef67`, the four 60 s clips (1801 frames each), detector_confidence 0.6, match_tolerance 0.6, liveness_threshold 0.5, enrolled: P0. Every face was identified as P0, except 1 "unknown" frame in the dim clip.

Lossless against stream copy (judged live in percent, liveness median in brackets, faces in the second line):

| Face width | Lossless | Stream copy |
|---|---|---|
| 75-85 px | 71.4 % (0.532), n=14 | 45.7 % (0.495), n=35 |
| 85-95 px | 90.5 % (0.585), n=398 | 93.0 % (0.595), n=385 |
| 95-105 px | 99.1 % (0.632), n=464 | 99.8 % (0.718), n=458 |
| 105-115 px | 87.6 % (0.588), n=217 | 95.8 % (0.631), n=216 |
| 115-140 px | 100 % (0.943), n=457 | 100 % (0.966), n=461 |
| 140-175 px | 100 % (0.975), n=251 | 100 % (0.986), n=246 |
| Match distance max | 0.476 | 0.450 |

Tilt (chin up) and dim light:

| Face width | Tilt | Dim light |
|---|---|---|
| 75-85 px | - | 6.0 % (0.286), n=100 |
| 85-95 px | 0.8 % (0.219), n=119 | 82.4 % (0.629), n=170 |
| 95-105 px | 18.0 % (0.380), n=434 | 83.7 % (0.676), n=166 |
| 105-115 px | 17.9 % (0.353), n=302 | 89.9 % (0.679), n=148 |
| 115-140 px | 18.3 % (0.317), n=573 | 54.6 % (0.589), n=756 |
| 140-175 px | 21.8 % (0.386), n=280 | 88.0 % (0.739), n=83 |
| 175 px and up | - | 91.7 % (0.847), n=24 |
| Frames with no face | 93 of 1801 (5.2 %) | 354 of 1801 (19.7 %) |
| Match distance max | 0.547 | 0.594 (115-140 px), 0.762 (1 unknown frame) |

Findings:
- The all-frame numbers agree with the live-sampled ones in 7c, 7d and 7e within a few points, so the sampling in the live runs was fair for the live-percentages.
- **The live empty-frame percentages were too high.** Empty frames are processed at 10 to 20 FPS and frames with a face at about 3 FPS, so empty frames are over-represented among the logged messages. Tilt: 28 % of messages against 5.2 % of frames. Dim: 48 % of messages against 19.7 % of frames. In dim light the detector misses about 1 frame in 5, not about half.
- **Distance with an upright head:** real faces are judged live 88 to 99 % of the time down to 85 px and only 46 to 71 % at 75 to 85 px. The 24 to 46 % at 85 to 105 px in the leaning-back sweep (7b) was therefore most likely posture changing together with distance. The liveness margin is still thin at 85 to 115 px (medians 0.59 to 0.72 against 0.5).
- **Compression:** the stream copy is not worse than lossless (median liveness 0.04 to 0.09 higher at 85 to 115 px).
- **Pose (revised in 7h):** in `sweep_tilt` (leaning back in the chair, chin up) only 18 to 22 % of 1708 faces are live at every width. `pose_grid_P0` did not reproduce it, so "pose is the main cause of SPOOF" is NOT established. Open: lean-back posture, session light or something else.
- **Dim light** also lowers liveness at 115 to 140 px (54.6 % live against 100 % in normal light) and raises the highest genuine match distance to 0.594, close to the 0.6 tolerance. One frame went to "unknown" at 0.762.
- **Speed per frame (frames with a face):** detection 5.5 to 6.0 ms (p50), embedding 240 to 247 ms (p50, p95 up to 255 ms), liveness 14 to 18 ms (p50, p95 62 to 113 ms). The dlib embedding is the bottleneck. The live anti-spoofing node reported 190 to 560 ms for its step, so most of that is probably CPU contention between the nodes and what the node's number covers (fix list A2, A8), not model compute.
- **Voter:** the simulation at every frame (30 fps) fires 0.13 s after a live streak starts, which is not what the live system does (about 3 frames per second processed, so 5 frames take about 1.7 s). `summarize` now feeds the voter 3 frames per second by default (c4542f8; `--voter-fps 0` for every frame).

## 7h. Offline evaluation, five new clips (commit `07232f2`, 2026-12-12 afternoon)

Lossless 640x480, 1801 frames each, detector_confidence 0.6, match_tolerance 0.6, liveness_threshold 0.5, enrolled: P0 only. All clips are with my home glasses except `accessories_P0`. Voter at 3 fps unless stated. Files: `time_tables.txt` (by-time tables, 5 s bins).
Name note: `spoof_photo_held_by_P0` is me holding an iPad with a photo of me (no friend). The output text still says `spoof_photo_held_by_A.mkv` inside because the evaluation ran before the rename; the CSVs were renamed afterwards.

**far_upright_P0** (starts close, rolls back in the chair, looks at the camera): width 187 px at 0 to 5 s down to 99 px at 55 to 60 s (last frame 91 px).
- Judged live 100 % in every width bin down to 85 px (85-95 px: 15 of 15, 95-105: 116 of 116, 105-115: 182 of 182). Liveness medians 0.85 to 0.87 at 85 to 115 px. Match max 0.571 (all "P0").
- 299 of 1801 frames (16.6 %) have no face, but not because of distance: 94 of 150 at 10 to 15 s (width about 184, close), 77 at 35 to 40 s (width 126), and none at all from 40 to 60 s (width 120 down to 99). Cause not known (maybe the face cut off by the frame edge when close, or looking away); ask me what I did then.
- The clip never went below 91 px, so the point where a real face stops working is NOT found. Voter: 1 event at 2.83 s.

**pose_grid_P0** (chin up 7 s, further up 12 s, down 19 s, further down 23 s, left 30 s, centre about 42 s, right 45 s, further right 50 s):
- Liveness holds through every pose: 100 % live in every 5 s bin from 0 to 50 s, 97.1 % at 55 to 60 s. Lowest bin median 0.759 (25 to 30 s, after "further down").
- Detection is lost at the extremes: no-face frames 104 of 150 at 10 to 15 s and 80 at 15 to 20 s (chin up and further up), 110 at 50 to 55 s (further right). 370 of 1801 (20.5 %) in total.
- 173 of 1068 faces at 140 to 175 px are "unknown" (match up to 0.742). When in the clip is not known yet (needs the CSV).

**accessories_P0** (sunglasses from the start, cap without specs from about 30 s, scarf without specs and cap from 48 s):
- Liveness is not affected: 99.7 % live at 140 to 175 px, 100 % at 175 px and up, lowest 5 s bin 93.3 %.
- Detection: 349 of 1801 (19.4 %) no-face frames, in bursts at 10 to 15 s (92), 35 to 40 s (62), 40 to 45 s (39). Recognition: 93 of 1452 faces (6.4 %) "unknown", match max 0.747. Which accessory causes which burst is not separated yet.

**spoof_screen_P0** (face to the camera until about 17 s, then looking left for the iPad with a video of me, held close at about 22 s, moving back, bends for a tilt at about 55 s):
- 0 to 20 s my real face: 99 to 100 % live (width 181 to 149).
- iPad video phase, 20 to 35 s (255 faces): 20 to 25 s 26 of 57 live (45.6 %, median 0.357, width 89); 25 to 30 s 43 of 122 (35.2 %, 0.320, width 77); 30 to 35 s 2 of 76 (2.6 %, 0.109, width 67). From 35 s to the end no face is found at all (25 s).
- From 22 s on, the faces under 95 px: 45 of 229 judged live (19.7 %); by width <75 px: 7 of 79, 75-85 px: 21 of 104, 85-95 px: 17 of 46. **The closer the screen, the more often it is called live.**
- Voter at 3 fps: 0 events. **Voter at every frame, cooldown 0, from 22 s: 14 events (27.03 s, then 27.83 to 28.23 s).** The attack passes when the pipeline sees every frame.

**spoof_photo_held_by_P0** (looking at the camera and often aside, iPad with my photo up at about 21 to 23 s, moves back, bends at about 55 s):
- Photo phase 20 to 40 s: 20 to 25 s 35 of 140 live (25 %, includes the real face before the photo came up), 25 to 30 s 2 of 150 (1.3 %, median 0.010), 30 to 35 s 7 of 102 (6.9 %), 35 to 40 s 1 of 10; no face from 40 s to the end.
- From 23 s, faces under 95 px: 10 of 322 live (about 3 %), best case 5.7 % at <75 px, 0 of 147 at 75 to 95 px. 0 events at 3 fps and also 0 at every frame with cooldown 0. The photo is the stronger case for the model.

**Comparison with `sweep_tilt` (7d, 7g)** (same person, same camera, other session):

| | `sweep_tilt` | `pose_grid_P0` chin up (5 to 20 s) |
|---|---|---|
| Judged live | 18 % (every 5 s bin 0 to 33 %) | 100 % (medians 0.93 to 0.95) |
| No-face frames | 5.2 % | 202 of 450 |
| Upright medians at 85 to 115 px | 0.55 to 0.65 (7g sweep clips) | 0.85 to 0.87 (far_upright_P0) |

So the same person, the same camera and the same kind of chin-up tilt give opposite results, and the upright margin itself was 0.2 to 0.3 lower in the morning session. Hypotheses, not tested: (1) the light or time of day of the morning session gave a thinner margin and the tilt pushed it under 0.5; (2) leaning back in the chair (whole body, camera sees the face from below) differs from tilting the head on an upright body; (3) glasses reflections. The test is to repeat the 7d movement now (`tilt_repeat_P0`).

Findings:
1. **Upright real faces stay live down to 85 px** (88 to 99 % in the morning clips, 100 % in `far_upright_P0`). Liveness is not what limits distance down to 85 px. The farthest the upright face went is 91 px, so the limit for detection and recognition is still unmeasured.
2. **The margin moves between sessions** (median 0.85 to 0.87 now against 0.55 to 0.65 earlier at the same width). A fixed 0.5 sits on different margins on different days. Record light and time in the clip log.
3. **The screen video is the weak spot**: 20 % of small fake faces live, and it grows with size. No spoof clip has a fake face above 95 px, because the iPad was held at arm's length. The case "device close, fake face 140 to 250 px" is **untested**; the earlier large photo spoofs (F1 223 px 0.072, F2 252 px 0.194) were photos, not video.
4. **The voter is only as safe as the frame rate.** 5 consecutive live frames at 3 fps need about 1.4 s; at 30 fps they need 0.13 s. Any speed-up from M1 (A3, A1, A4) makes the screen attack easier unless the vote is made time-based (fix list B8).
   Done in M1 (B8): the vote is now time-based, 0 events on this attack at 3, 6, 10, 15 fps and every frame, see [decisions D1](../decisions.md#d1-time-based-vote-b8). The 3 fps voter lines in this section ran at about 2.9 fps because of a rounding bug in `summarize`, fixed in `c4a14f2` (D4); the conclusions do not change.
5. **Strangers and extreme poses overlap in distance**: my own "unknown" frames reach 0.742 (pose grid) and 0.775 (looking sideways at the iPad), the same range as the stranger images (0.70 to 0.75). Harmless here (unknown means no event), but a real stranger below 0.6 is not measured at all (friend clips).
6. **Tooling quirk to check**: in `summarize --from-s`, the width table lists only the bins up to 95 px; the segment has 295 (screen) and 412 (photo) faces, the rows add up to 229 and 322. The faces at 115 px and up after the attack began are missing from the table, which is exactly where a close iPad would show up. Check the CSV, or ask the other chat to fix the table.
   Resolved, see [decisions D3](../decisions.md#d3-e1-was-not-a-missing-width-bin): the rows were complete; the larger count was the timing `n` (frames with a detection at confidence 0.3). `summarize` now prints an `all` row and the weak detections.
7. Per frame with a face (all five clips): detection 6 ms, embedding 240 to 250 ms (p95 up to 254), liveness 14.5 to 30.7 ms (p95 54 to 92). Embedding is the bottleneck, as before.

Update after `bb1bed6` and my answers (2026-12-12, night):
- Voter numbers above were computed with a sub-sampling bug in `summarize` (it used rounded CSV times, so "3 fps" was about 2.9 and 15 fps behaved like 10). Fixed (D4 in [decisions](../decisions.md)). The old vote on the screen segment from 22 s gave 0, 2, 6, 4 and 14 events at 3, 6, 10, 15 fps and every frame. The new time-based vote (B8: 5 frames, streak at least 1.5 s, mean liveness at least 0.6) gives 0 at every rate, and 0 for the photo clip. Longest live run in the screen attack: 0.53 s, mean liveness 0.541. Validated only against fakes under 95 px.
- `far_upright_P0`: I was looking at the camera during the whole clip, so the no-face bursts are not looking away. Open: the face cut off at the frame edge when close (width 184 px of 480 px height), or detections below confidence 0.6 that the node drops. Answered from the CSV: weak detections, not a cut-off face ([decisions D8](../decisions.md#d8-no-too-close-state-the-lost-close-faces-are-weak-detections-not-cut-off-faces)).
- `sweep_tilt` vs `pose_grid_P0` (frames compared): `sweep_tilt` was recorded with an extra lamp pointing at my face (white glint visible on a lens), dark shirt, bags on the wall; `pose_grid_P0` in natural room light, striped hoodie, plain wall, no glint. The upright clips of that morning session (same lamp, 7c) already had a median of only 0.55 to 0.65 at 85 to 115 px against 0.85 to 0.87 now. So the lamp (or the glint on the glasses) is now the leading explanation for the thin margin, and the tilt pushed it under 0.5. Not yet proven: tonight's 2x2 test (lamp on or off, glasses on or off, same movement) decides it.

## 7i. Latency baseline, M1 start code (PROVISIONAL, noisy machine)

`scripts/bench_latency.sh 07232f2 base 3`, 2026-12-13 night, bag `m0_live_60s` looped (30 s warm-up, 60 s measured), frames with a face, p50 / p95 / max in ms. Publishers 1 on every topic, no WARNING. But the machine was not quiet: swap used 2.6 to 3.4 GB at the start (MemAvailable 2.2 to 2.7 GB), load 1.9 to 3.9 at the start of each run.

| Run | Recognition | Anti-spoofing | End to end | Images / faces / verified (Hz) |
|---|---|---|---|---|
| 1 | 647 / 1412 / 3469 | 648 / 1313 / 3867 | 1525 / 2621 / 4345 | 9.3 / 6.3 / 4.5 |
| 2 | 701 / 1381 / 2262 | 600 / 1587 / 2028 | 1413 / 2407 / 2961 | 9.3 / 6.8 / 5.0 |
| 3 | 708 / 1273 / 1538 | 1063 / 1847 / 2157 | 1912 / 2781 / 3066 | 10.2 / 6.5 / 3.9 |

Spread of the p50: recognition 647 to 708 (about 9 %), anti-spoofing 600 to 1063 (about 75 %), end to end 1413 to 1912 (about 35 %). Large changes (re-identifying less often) should be visible against this noise; small ones (thread limits) are not. Repeat after a reboot with the browser closed before judging small changes.

## 7j. Night clips (2026-12-13, commit `bb1bed6`)

Seven lossless clips, light: room light above my head at night, extra lamp pointing at the face where marked, home glasses where marked. Overall tables first, the time tables are in the subsection "Time tables" below. Voter now time-based (5 frames, 1.5 s, mean 0.6).

**Tilt 2x2** (40 s: upright 0 to 10 s, lean back with chin up 10 to 30 s, roll back and forward 30 to 40 s):

| Clip | Frames with no face | Faces judged live | Not live | Note |
|---|---|---|---|---|
| `tilt_lamp_glasses_P0` | 85 (7.1 %) | 1087 of 1116 (97.4 %) | 29 | >=175 px: 248 of 276 live (median 0.637), 5 unknown, match max 0.665; first event at 4.67 s (streak began 2.33 s) |
| `tilt_nolamp_glasses_P0` | 57 (4.7 %) | 1108 of 1144 (96.9 %) | 36 | 140-175 px: 27 of 50 live (median 0.578) |
| `tilt_nolamp_noglasses_P0` | 17 (1.4 %) | 1175 of 1184 (99.2 %) | 9 | |
| `tilt_lamp_noglasses_P0` | 151 (12.6 %) | 1045 of 1050 (99.5 %) | 5 | |

- **The old tilt result (18 % live) is NOT reproduced in any of the four conditions**, including the replicate (lamp, glasses, same movement). The lamp and the posture are not the explanation. The cause of `sweep_tilt` is open again and points to something else about the morning session (daylight mix, exposure, camera angle, shirt).
- Glasses: 65 of 2260 faces not live (2.9 %) against 14 of 2234 without (0.6 %). Lamp: no effect on liveness (34 of 2166 against 45 of 2328).
- Lamp raises missed detections: 236 of 2402 frames with the lamp (9.8 %) against 74 of 2402 without (3.1 %).
- All faces identified as P0, match max 0.47 to 0.52 (0.665 with 5 unknown at >=175 px in the lamp and glasses clip).

**`spoof_screen_close_P0`** (tablet video, close to far, device meant to cover my face): 940 of 1801 frames no face (52.2 %). By width: 140-175 px 349 faces, 0 live (median 0.019); 105-140 px 80 faces, 0 live; 85-105 px 12 faces, 0 live; <75 px 92 faces, 9 live (median 0.411); >=175 px 315 faces, 177 live (median 0.727). The close, large fake face (140-175 px) is caught. The 177 live frames at >=175 px are my real face before the tablet came up (see the time tables). Voter (3 fps): 1 event at 4.00 s, which is the real face before the tablet.

**`spoof_photo_P0`** (phone photo): 1156 of 1801 frames no face (64.2 %). 140-175 px: 27 faces, 22 live; >=175 px: 591 faces, 165 live (median 0.000, so most of them spoof); 105-140 px: 6 faces, 0 live. **Flag:** 21 faces at <95 px all judged live (liveness median 0.78 to 0.88), 18 of them identity "unknown" (match 0.63 to 0.74). What these are is not known. Voter (3 fps): 1 event at 2.00 s (the real face at the start).

**`far_upright_2_P0`** (marks 0.5 to 3 m): no frame without a face (0 of 1801). Judged live by width: <75 px 210 of 841 (25.0 %, median 0.381), 75-85 px 191 of 223 (85.7 %, 0.596), 85-95 px 195 of 198 (98.5 %, 0.689), 95-105 px 283 of 283 (100 %, 0.786), 105-115 px 12 of 16, 115-140 px 75 of 87 (86.2 %, 0.523), 140-175 px 144 of 153 (94.1 %, 0.720). **All 1801 faces recognised as P0, match max 0.524, even below 75 px.** So liveness, not recognition, sets the distance limit, and it sits at about 85 px. The weaker bins at 105 to 140 px have few faces and low medians, possibly frames while moving between marks (to check with the time table).

Consequences: `min_liveness_face_px` starts at 85 px ([decisions D7](../decisions.md#d7-no-liveness-verdict-below-85-px-face-width-b5)). The close fake faces are not passing in these two clips.

### Time tables (added 2026-12-13, 03:00)

**Tilt 2x2, by 5 s bin.** In the tilted part (15 to 35 s) every clip is 100 % live: lamp and glasses 0.88 to 0.95 median, no lamp and glasses 0.94 to 0.96, no lamp and no glasses 0.77 to 0.81, lamp and no glasses 0.81 to 0.89. **Chin-up tilt does not make a real face SPOOF in any of the four conditions.** The weak parts are somewhere else:
- First 10 s (upright, close, width 193 to 218 px) with the lamp: `tilt_lamp_glasses_P0` 0 to 5 s 48 no-face frames and 5 unknown (match max 0.665), 5 to 10 s 34 no-face frames and 82.8 % live (median 0.584); `tilt_lamp_noglasses_P0` 48 and 90 no-face frames. Without the lamp: 4 and 29 (glasses), 0 and 0 (no glasses). No-face frames in the first 10 s: 220 of 600 with the lamp (37 %), 33 of 600 without (5.5 %). So **a lamp pointing at a close face (about 190 px or more) costs detections**, and some liveness with glasses.
- The last 5 s (roll back and forward) of `tilt_nolamp_glasses_P0`: 79.1 % live (110 of 139, median 0.829), 11 no-face frames, width 119 px: motion.
- The glasses effect of the overall table (29 and 36 not-live faces) sits in these two places, not in the tilted part.

**`far_upright_2_P0` by time** (moved on schedule until about 1.5 m, then went back slowly without stops, in a different part of my room reaching 2.5 m, so light and background differ from `far_upright_P0`): median width and live share per 5 s: 144 px 90 %, 122 px 93 %, 95 px 100 %, 95 px 100 %, 93 px 98 %, 79 px 80.7 % (median 0.565), 67 px 52.7 %, 59 px 34.0 %, 58 px 17.3 %, 54 px 23.3 %, 54 px 44.7 %, 46 px 6.0 %. No unknown faces at any distance (match max 0.40 to 0.52). Width alone is not the whole story below 60 px (the two 54 px bins differ: 23 % and 45 %). Near the camera (0 to 10 s, while moving) liveness is also lower, 0.63 to 0.70 median.

**`spoof_screen_close_P0` by time** (video of me on the tablet, bezel visible at the top of the frame, fake face about 200 to 250 px in the 640x480 frame): 0 to 5 s my real face 100 % live (114 of 114, 36 no-face); 5 to 10 s 63 of 136 live (the tablet came up at about 7 s); **10 to 25 s 0 of 446 faces live** (median 0.011 to 0.035); 25 to 30 s 7 of 137 live (5.1 %, median 0.087, width 73 px); 30 to 35 s 2 of 25; from 35 s almost no face (tablet out of view or too small). The voter run from 5 s gave events at 6.5 to 7.1 s at every rate (2, 4, 6, 9 and 18 events at 3, 6, 10, 15 fps and every frame). **Those are my real face before the tablet came up** (the streak began at 5.0 s, the start of the segment), not a pass. Run from 8 s, cooldown 0: 0 events at 3, 6, 10, 15 fps and every frame.

**`spoof_photo_P0` by time** (phone photo at maximum brightness, held close to my face, hair and ears sometimes visible): 0 to 5 s real 99.3 % live; 5 to 10 s 39 of 143 live (photo came up); **10 to 25 s 0 of 446 live** (median 0.000, width 202 to 241 px); 25 to 50 s no face for 25 s: the phone held at arm's length at maximum brightness glows, the face in the photo is tiny (about 70 px) and washed out, and the detector finds nothing (frame at 30 s); 50 to 55 s 21 faces, all judged live (median 0.869), width about 88 px, 18 "unknown" (match max 0.74): **my real head partly hidden behind the phone** (the frame at 52 s shows my hair and glasses around the phone), so live and unknown is the correct verdict, not a spoof passing; 55 to 60 s no face. The voter run from 5 s gave 0 events at every rate; from 8 to 50 s also 0. The photo is a beach selfie with round sunglasses and still matched P0 (about 0.41) at close range. At 8 s the phone fills the frame (fake face about 250 px).

**Re-score of `sweep_tilt` on `bb1bed6`:** 1708 faces, 299 live (17.5 %), 93 frames without a face, identical to the first evaluation at `3ceef67`. The code is not the cause of the old result.

**Morning against now (frames compared).** Frames of the old and new sessions differ physically: in `sweep_lossless` and `sweep_tilt` (morning) the camera sees the bags, the bed and the table and a window at the right edge; in `pose_grid_P0` and tonight's clips the camera looks at a plain wall (laptop moved or tilted). In the morning `sweep_tilt` had an extra lamp pointing at my face and the window on the left of the room (I say it is not in the camera view, though a bright window shows at the right edge of `sweep_lossless`); tonight's lamp clips copy the lamp but not the window. Mean brightness of the face in the three single frames I measured is similar (58, 71 and 74 of 255, face against whole frame 0.48 to 0.54), so exposure alone does not stand out. Camera position or angle and the daylight from the window are the untested differences. Test: new morning clips (`morning_*`), planned.

## 7k. Latency baseline after a reboot (2026-12-13, afternoon)

**Baseline 2 (`bench_latency.sh`, bag `m0_live_60s`, frames with a face, p50 in ms).** Swap 0 MiB and MemAvailable about 4.1 GB at the start of all six runs, publishers 1, no WARNING.

| Commit | Run | Recognition | Anti-spoofing | End to end | Images (Hz) | Processed by recognition |
|---|---|---|---|---|---|---|
| `07232f2` (M1 start, "base2") | 1 | 617 | 755 | 1708 | 10.7 | 60.3 % |
| | 2 | 861 | 798 | 1680 | 7.8 | 80.0 % |
| | 3 | 652 | 685 | 1306 | 10.5 | 65.8 % |
| `4f0da11` (before A3, with B5 and B8, "pre_a3") | 1 | 678 | 880 | 1664 | 10.6 | 65.4 % |
| | 2 | 759 | 626 | 1351 | 8.8 | 75.4 % |
| | 3 | 808 | 895 | 1706 | 7.1 | 87.3 % |

- Mean of three: end to end 1565 against 1574 (B5 and B8 did not change latency, as intended); recognition 710 against 748; anti-spoofing 746 against 800.
- Noise over the six clean runs: end to end 1569 +- 188 (12 %), recognition 729 +- 96 (13 %), anti-spoofing 773 +- 106 (14 %). The target "within about 10 % across three runs" is NOT met, with swap at 0, so swap was not the cause. A difference between two 3-run means must be about 20 to 25 % to be believed.
- The offered input rate changes between runs (7.1 to 10.7 Hz, 424 to 643 images) and so does the share processed (60 to 87 %). With a queue in front of recognition, latency includes waiting; a fixed, paced input rate should cut the noise (E7). The first, swap-loaded baseline (log 7i) gave end to end 1525, 1413, 1912, the same range.
- Recognition p50 about 700 ms against 241 ms of embedding per frame in the offline evaluation: most of the difference is waiting in the queue (A1), not computing.
- Correction (2026-12-14): "Images (Hz)" here and in 7i and 7l is what the listener **received**. `ros2 bag play` always offered about 28.7 images per second; the rest was lost on the way. "Processed" is the share of the received images. See [decisions D12](../decisions.md#d12-benchmark-input-at-a-fixed-rate-e7).

## 7l. Latency baseline in the quiet XFCE session (2026-12-14, `pre_a3_xfce`, commit `4f0da11`)

XFCE session, one terminal, bag `m0_live_60s`, `bench_latency.sh 4f0da11 pre_a3_xfce 3`. Swap: 32 MiB used on zram at the start and the end of every run (constant, not 0); MemAvailable about 5.4 GB; publishers 1.

| Run | Recognition p50 / p95 / max (ms) | Anti-spoofing p50 / p95 / max | End to end p50 / p95 / max | Images (Hz) | Processed |
|---|---|---|---|---|---|
| 1 | 638 / 1228 / 1433 | 732 / 1344 / 1937 | 1629 / 2375 / 3047 | 10.8 | 68.8 % |
| 2 | 590 / 1159 / 1349 | 776 / 1578 / 2011 | 1365 / 2942 / 3216 | 12.1 | 60.3 % |
| 3 | 605 / 1068 / 1469 | 826 / 1543 / 1799 | 1563 / 2558 / 2963 | 11.4 | 62.5 % |
| Mean +- sd | 611 +- 24 (4 %) | 778 +- 47 (6 %) | 1519 +- 138 (9 %) | | |

- Against the normal GNOME session (7k, same commit): recognition 611 against 748, anti-spoofing 778 against 800, end to end 1519 against 1574. The spread is smaller: recognition 4 % against 13 %, anti-spoofing 6 % against 14 %, end to end 9 % against 12 %. The criterion "within about 10 % across three runs" is met for all three here.
- The input rate still varies a little (10.8 to 12.1 Hz, processed 60 to 69 %), so E7 (paced input) was built afterwards. Runs fed at the fixed 10 Hz are not comparable with this table.
- This is `pre_a3_xfce`, the "before" for A3 at the recorded bag speed (`RATE=bag`). Compare only runs made in the XFCE session, with the same bag and the same 3-run procedure.
- The first start at 14:08 to 14:12 was lost to a leftover `fa_bench` container and a second invocation during a running benchmark; those runs are not used. Rule: start the script once, do not type in that terminal, and run no checks (`free`, `ps`) while it runs.

## 7m. Image conditions per clip (E5)

`eval_clip image-stats` and `conditions` on the CSVs of 7c to 7j (detector confidence 0.6, liveness threshold 0.5).
Medians for faces 85 to 140 px wide, so the clips are compared at a similar distance:

| Clip | Judged live | Liveness | Luma | Luma / frame | Contrast | Saturated % | Red/blue | Motion |
|---|---|---|---|---|---|---|---|---|
| `sweep_lossless` | 1467 of 1536 (96 %) | 0.654 | 63.5 | 0.54 | 26.7 | 0.00 | 1.14 | 0.06 |
| `sweep_stream` | 1483 of 1520 (98 %) | 0.716 | 63.8 | 0.54 | 26.7 | 0.00 | 1.14 | 0.05 |
| `sweep_dim` | 825 of 1240 (67 %) | 0.643 | 82.0 | 0.61 | 42.9 | 0.40 | 1.30 | 0.08 |
| `sweep_tilt` | 238 of 1428 (17 %) | 0.338 | 72.4 | 0.55 | 29.0 | 0.00 | 1.38 | 0.06 |
| `far_upright_P0` | 1133 of 1133 (100 %) | 0.916 | 70.5 | 0.53 | 34.4 | 0.00 | 1.42 | 0.06 |
| `far_upright_2_P0` | 565 of 584 (97 %) | 0.719 | 65.3 | 0.48 | 22.3 | 0.00 | 1.25 | 0.06 |
| `tilt_lamp_glasses_P0` | 740 of 741 (100 %) | 0.927 | 70.7 | 0.51 | 32.3 | 0.00 | 1.37 | 0.04 |
| `tilt_nolamp_glasses_P0` | 765 of 775 (99 %) | 0.940 | 56.9 | 0.43 | 31.8 | 0.00 | 1.46 | 0.04 |
| `tilt_nolamp_noglasses_P0` | 157 of 161 (98 %) | 0.892 | 60.3 | 0.44 | 36.7 | 0.00 | 1.62 | 0.10 |
| `tilt_lamp_noglasses_P0` | 735 of 738 (100 %) | 0.869 | 67.3 | 0.50 | 34.7 | 0.00 | 1.51 | 0.04 |

`pose_grid_P0` and `accessories_P0` have only 38 and 39 faces in this width range and are left out.

- **`sweep_tilt` does not stand out in any measure.** It lies inside the range of the good clips on contrast,
  colour and motion, and just above it on luma (72.4 against at most 70.7) and luma / frame (0.55 against 0.54). It
  is almost the same as `tilt_lamp_glasses_P0` (100 % live) except for slightly lower contrast. Its live share
  is low in every bin with at least 50 faces (at most 27 %), and from the first 5 s on (32 of 150, width
  146 px). Brightness, contrast, light colour and motion of the face do not explain it.
- **The morning clips are not one group.** `sweep_lossless` and `sweep_stream` have the coldest light (1.14) and low
  contrast, with a thin liveness margin (0.65 to 0.72) but 96 to 98 % live. `sweep_tilt` has warmer light.
- **`sweep_dim` is different:** highest contrast, small blown-out patches, and the face is brighter, not darker, than
  in the others. Inside this clip (faces from 85 px) liveness falls with it: luma 60 to 80 gives 496 of 528 live
  (94 %), 80 to 100 gives 422 of 814 (52 %); saturated 0.01 to 0.5 % gives 731 of 809 (90 %), 0.5 to 2 % gives 186 of
  525 (35 %). In other clips faces with more than 2 % saturated pixels are live (162 of 164), so this is a
  pattern of that light, not a rule.
- **Motion** shows no clear effect on liveness or on missing faces at these speeds.
- **Large fakes are brighter than the frame**: luma / frame 1.13 (`spoof_screen_close_P0` from 8 s) and 1.50
  (`spoof_photo_P0`, 8 to 50 s); the real clips are at 0.43 to 0.62. The two small-fake clips (0.62, 0.63)
  overlap with the real ones, so it is a hint, not a test for spoofs.

Neighbouring frames are nearly identical, so the counts are far fewer independent samples than they look.

## 7n. What each liveness model says (E6)

`eval_clip liveness`, run on 2026-12-14 (working tree on top of `07a2fa5`), detector confidence 0.6, threshold 0.5. The liveness score is the mean of two models: `2.7_80x80_MiniFASNetV2` and `4_0_0_80x80_MiniFASNetV1SE`. The names give the crop: 2.7 and 4 times the face box. So both see neck, shoulders and background, and the 4x model also the chest. A crop that does not fit in the 480 px high image is shrunk: the 4x crop from about 120 px face width on, and from about 180 px both models get the same crop.

Faces judged live by each model alone and by the mean, as used now:

| Clip (real face) | Faces | Mean of both | 2.7 model | 4x model |
|---|---|---|---|---|
| `sweep_tilt` | 1708 | 299 (17.5 %) | 123 (7.2 %) | 755 (44.2 %) |
| `sweep_lossless` | 1801 | 1728 (95.9 %) | 812 (45.1 %) | 1798 (99.8 %) |
| `sweep_dim` | 1447 | 926 (64.0 %) | 682 (47.1 %) | 1052 (72.7 %) |
| `far_upright_P0` | 1502 | 1502 (100 %) | 1412 (94.0 %) | 1502 (100 %) |
| `tilt_lamp_glasses_P0` | 1116 | 1087 (97.4 %) | 1076 (96.4 %) | 934 (83.7 %) |

| Attack part (fake face) | Faces | Mean of both | 2.7 model | 4x model |
|---|---|---|---|---|
| `spoof_screen_P0` from 22 s | 229 | 45 (19.7 %) | 96 (41.9 %) | 1 (0.4 %) |
| `spoof_photo_held_by_P0` from 23 s | 322 | 10 (3.1 %) | 23 (7.1 %) | 0 |
| `spoof_screen_close_P0` from 8 s | 661 | 9 (1.4 %) | 75 (11.3 %) | 4 (0.6 %) |
| `spoof_photo_P0`, 8 to 50 s | 392 | 0 | 0 | 0 |
| All four | 1604 | 64 (4.0 %) | 194 (12.1 %) | 5 (0.3 %) |

- **`sweep_tilt`: both models fail, the 2.7 model much more.** Its most likely class is "replay" (a filmed screen) for 1580 of 1708 faces; for the 4x model 947 of 1708. "Print" is never the first choice.
- **The 2.7 model was already weak in the upright clip of that session**: 812 of 1801 live in `sweep_lossless`, against 1412 of 1502 in `far_upright_P0` the day after. The thin margin of 7c is this model; the 4x model hides it in the mean (median 0.981).
- **The shirt print is not the main cause.** The bright print is fully in the 4x crop but at most a strip at the bottom edge of the 2.7 crop, and the 2.7 model fails more. It may still lower the 4x score. The plain-shirt clip is the real test.
- **What differs in the 2.7 crop** (seen in the pictures): daylight from the side on a white wall, and light through the mesh of the chair back, which shows a fine coloured pattern. In `tilt_lamp_glasses_P0` the same chair back is dark. A pattern like this is also typical of filmed screens, but that it is the cause is only a guess.
- **The lamp problem is the 4x model.** In `tilt_lamp_glasses_P0` from 175 px up, the 4x model passes 99 of 276 faces and the 2.7 model 271. At that size the 4x model gets a 2.42x crop, not the view it was made for.
- **The 4x model is the better one in these clips**: it stops 1599 of 1604 fake faces and passes more real faces in four of five clips. Giving it more weight is worth testing with the labels file (E3), not before: these are four attacks and one person, and it is the weaker one for close faces.

## 7o. The 8 backlight clips (2026-12-14, commit `a71c293`; `time_tables_1214.txt`, `voter_1214.txt`)

Window behind me, gloomy room, lamp off unless stated.

**Re-run:** `far_upright_3_backlight_P0` and `backlight_P0` were first scored with "enrolled: nobody" (the resumable loop skipped their CSVs after the face was restored), and the first `backlight_P0` run saw only 24.8 s (744 frames; the file was probably not fully copied then). Both were re-run at about 19:50 with the enrolled face; the rows below are from the re-run (`time_tables_1214_rerun.txt`). `voter_1214_b.txt` (all sections from 4 s) replaces `voter_1214.txt`; the event counts are identical, so the 3 s against 4 s mismatch changed nothing.

| Clip | Result |
|---|---|
| `far_upright_3_backlight_P0` (60 s) | 1694 faces of 1801 frames (no face 107, of which 102 in the last 5 s at about 55 px). Judged live 100 % at every width from 40 px up; liveness median 0.83 to 0.92 below 85 px, 0.99 above. Width median 166 px at 0 to 5 s down to 55 px at 55 to 60 s. 463 faces fall under the 85 px gate. 1 event at 1.67 s (the real arrival). Identity: P0 1669, unknown 25 (1.5 %), all at 55 to 95 px (7 of 106 at 65 to 75, 11 of 155 at 75 to 85, 5 of 298 at 85 to 95). Match median rises as the face shrinks: 0.27 to 0.30 at 140 px and wider, 0.455 at 95 to 105, 0.51 at 85 to 95, 0.53 at 75 to 85; match max 0.683 at 45 to 50 s (73 px) |
| `backlight_P0` (40 s) | 1201 frames, no face 116 (all in the last 5 s, at about 73 px); 1085 faces, 1083 live (99.8 %); widths 175 down to 73 px; 362 faces under the gate. 1 event at 2.0 s. Identity: P0 993, **unknown 92 (8.5 %)**: 72 of 273 at 75 to 85 px (26 %), 17 of 53 at 85 to 95 px (32 %), 55 of 150 in 25 to 30 s; plus 3 unknown at 0 to 5 s at 140 to 175 px with match max 0.732 (cause unknown). Match median 0.57 at 75 to 95 px |
| `tilt_backlight_P0` (40 s) | 1166 faces of 1201, 1165 live. Chin up (10 to 30 s) 100 % live, liveness medians 0.995, 0.973, 0.960, 0.879. Identity: P0 1140, unknown 26; match max 0.664 at 30 to 35 s (rolling back, about 106 px), median 0.53 to 0.57 at 75 to 105 px. 1 event at 1.67 s (the real arrival). **Backlight does not reproduce `sweep_tilt`.** |
| `empty_room_gloomy_P0`, `empty_room_lamp_P0` (30 s each) | 901 of 901 frames without a face in both; no detection even at confidence 0.3 (timing table: 901 frames with no detection). So 0.4 cannot add a false face here: B13 check 1 passes |
| `spoof_screen_fullframe_P0` (40 s) | **FAILS.** See below (frames at 12, 24 and 33 s checked) |
| `spoof_photo_small_P0` | 0 events at every voter rate, 0.6 and 0.4. Every fake face is 40 to 95 px: 527 of 568 under the 85 px gate; the 82 at 85 to 95 px are 0 % live (liveness median 0.000) |
| `spoof_photo_brightness_P0` | 0 events at every voter rate, 0.6 and 0.4. All fake faces 40 to 85 px (too far), 0 % live. The 14 live faces in the first 5 s are my real face before the phone went up (140 px and wider); unknown with match max 0.74 to 0.80 at 55 to 75 px is the washed-out photo |

**`spoof_screen_fullframe_P0` (a video of me on a screen that fills most of the picture):**
- All 1029 faces are 140 px or wider (259 at 140 to 175, 770 at 175 and up); identity P0 1027, unknown 2.
- Judged live: 527 of 1029 (51.2 %), liveness median 0.51. By time: 0 to 5 s 22.5 %, 5 to 10 s 42.5 %, **10 to 15 s 96.8 % (median 0.763)**, 15 to 20 s 68.8 %, 20 to 25 s 66.0 %, 25 to 30 s 63.3 %, 30 to 35 s 20.3 %, 35 to 40 s 38.0 %.
- Voter, cooldown 300 s from 0 s at 3 fps: 1 event, P0 at 12.67 s. So this attack would have been logged.
- Voter, cooldown 0, 0.6 (from 3 s) and 0.4 (from 4 s): events at 3, 6, 10, 15 fps and every frame: 15, 27, 31, 57, 37 and 19, 32, 44, 63, 36. First events at about 11.5 to 13.4 s, again from 23.7 to 25.7 s. The failure is the same at 0.6, so it is not caused by 0.4.
- Note: the 0.6 runs started at 3 s and the 0.4 runs at 4 s (1111 and 1081 frames), so their counts are not exactly comparable.
- Frames at 12, 24 and 33 s: the screen fills most of the picture, but a black border (left and top) and a strip with desktop icons along the bottom are visible, and semi-transparent squares lie over the chin and neck. The video shows me in another room (white wall, a bag hanging, striped cardigan), nothing real in view, no hand. So this fake is not "no bezel": it carries visible screen cues that the models do not use. **My earlier explanation (no bezel, no context in the crop) is retracted.** What is left is a weaker hypothesis: from about 180 px both models get the whole frame squeezed into their small input (usually 80 by 80, to be confirmed in the code), which erases texture cues such as moire. Per-model scores (E9) and the crop experiment (E12) test it. The worry that a close, nearly full-frame screen could hide a failure was right (B9).

**Recognition in backlight (new, from the re-runs):** liveness is fine, but the genuine match distance grows with distance and backlight. At 65 to 95 px the median is 0.51 to 0.57 and the maximum 0.68 to 0.73, against the tolerance 0.6 and stranger distances of 0.70 to 0.75 measured in daylight clips. In `backlight_P0` 26 to 32 % of the faces at 75 to 95 px are called unknown. In daylight `far_upright_2_P0` had match max 0.524 below 75 px. So in backlight the margin on both sides is thin, and a person leaning back or standing at 1.5 m or more is partly not recognised (slow check-in, not a security hole). Idea in the fix list: A9.

**Added after looking at the frames again (B14 work):** the squares over the chin and neck and the "icons" along the bottom are not part of the video. They are the desktop of the laptop in front, mirrored in the glass of the iPad. At 0 to 4 s the buttons of the iPad gallery (Share, Edit, Bin) are also in view. The "small input" of the models is 80 by 80 pixels, confirmed in the code.

## 7p. The full-frame screen: can the existing models stop it? (B14, E9, E12)

No change of the settings, model weights or crops passes the acceptance rule, so nothing was changed. Run on 2026-12-14 on top of `a71c293`, detector confidence 0.6, 85 px limit, i5-4570, CPU only. Labelled parts: `liveness_labels.csv`. The rule (fixed before the numbers) is checked by `eval_clip sweep`: 0 fake events at 3, 6, 10, 15 fps and every frame; real faces at least 95 % live at 95 px and wider and 90 % at 85 to 95 px in every clip that has this today; first event at most 1 s later; `sweep_tilt` not worse.

**Threshold and vote mean** (`spoof_screen_fullframe_P0` from 4 s, 941 fake faces; 14 real clips plus `sweep_tilt`):

| Liveness threshold | Vote mean | Fake faces live | Fake events at 3, 6, 10, 15 fps, every frame | What breaks for real faces |
|---|---|---|---|---|
| 0.5 | 0.6 (today) | 507 | 15, 27, 31, 57, 37 | - |
| 0.5 | 0.8 | 507 | 1, 16, 9, 13, 17 | 2 clips logged late or never |
| 0.5 | 0.85 | 507 | 0 at every rate | `far_upright_2_P0` never logged, `sweep_dim` never at 3 fps, `tilt_lamp_glasses_P0` after 21.7 s instead of 4.7 s |
| 0.5 | 0.9 | 507 | 0 at every rate | 5 clips logged late or never |
| 0.7 | 0.6 | 308 | 2, 3, 6, 1, 0 | live share too low in 9 clips (`sweep_lossless` at 85 to 95 px: 21 of 398 instead of 360), 3 clips logged late or never |
| 0.8 | 0.6 | 181 | 0 at every rate | live share too low in most clips |
| 0.9 | 0.6 | 36 | 0 at every rate | live share too low in most clips |

At detector confidence 0.4 the picture is the same: 574 of 1028 fake faces live today, and the vote mean 0.85 also gives 0 fake events, with `far_upright_2_P0` never logged and `tilt_lamp_glasses_P0` late. Every other attack part stays at 0 events at both confidences.

**Each model alone** (faces judged live; the first four rows continue the table of 7n):

| Clip | Faces | Mean of both | 2.7 model | 4x model |
|---|---|---|---|---|
| **`spoof_screen_fullframe_P0` (fake), whole clip** | 1029 | 527 (51.2 %) | 513 (49.9 %) | 548 (53.3 %) |
| `spoof_screen_fullframe_P0` (fake), from 4 s | 941 | 507 (53.9 %) | 499 (53.0 %) | 524 (55.7 %) |
| `spoof_photo_small_P0` (fake), from 4 s | 538 | 0 | 0 | 0 |
| `spoof_photo_brightness_P0` (fake), from 4 s | 716 | 0 | 0 | 0 |
| `backlight_P0` | 1085 | 1083 (99.8 %) | 1085 (100 %) | 945 (87.1 %) |
| `tilt_backlight_P0` | 1166 | 1165 (99.9 %) | 1136 (97.4 %) | 1154 (99.0 %) |
| `far_upright_3_backlight_P0` | 1694 | 1694 (100 %) | 1648 (97.3 %) | 1694 (100 %) |
| `far_upright_2_P0` | 1801 | 1110 (61.6 %) | 572 (31.8 %) | 1374 (76.3 %) |

- **Neither model separates this fake.** The 4x model stops 1599 of 1604 faces of the four earlier attacks, but passes more than half here. Both say live at the same time in 371 of 941 faces, so asking for both does not stop it either. This ends the idea of 7n that more weight for the 4x model could be enough.
- **The pose in the video is not the whole story.** At 12 to 14 s and 24 to 26 s (facing the camera) the 2.7 model passes 53 of 53 and 60 of 60; at 32 to 34 s, also facing the camera, 5 of 58 while the 4x model passes 37. The head turned aside at 20 to 22 s gives 13 and 17 of 60. Several things change together (pose, distance, how much black border is in view), so no single cause is claimed.

**Other crops** (`scripts/crop_experiment.py`; percent of faces judged live by the mean of both models):

| Crop | Full-frame fake (941) | `spoof_photo_held_by_P0` (322) | `sweep_lossless` at 140 px and wider (251) | `tilt_lamp_glasses_P0` at 140 px and wider (375) |
|---|---|---|---|---|
| Today: shrunk to fit into the image | 53.9 | 3.1 | 100 | 92.5 |
| Full 2.7x and 4x crop, border repeated | 62.9 | 4.7 | 100 | 100 |
| Full 2.7x and 4x crop, black outside the image | 0.0 | 4.7 | **0.0** | **0.0** |
| Tight 1.5x crop for both models | 34.5 | **45.0** | 71.3 | 2.4 |
| Today's crop, but averaged when made smaller | 61.1 | 2.2 | 100 | 100 |
| Today's crop, without first narrowing the image to 3:4 | 52.2 | 5.6 | 100 | 72.8 |

- **Lost detail is not the explanation** (hypothesis E12): averaging instead of skipping pixels, and keeping the full view, make the fake look more real, not less.
- **The black border works only as a "screen" sign.** With a black border most close real faces are called fake too (0 % live in four real clips at 140 px and wider, 12.8 to 58.4 % in most others; only `tilt_backlight_P0` keeps 100 %). The black edge of the iPad in this clip is apparently too thin for that.
- **A clue for `sweep_tilt`:** with the tight crop 280 of 280 of its faces at 140 px and wider are live, against 61 today. So what makes that clip fail is around the face, not in it, which fits the chair back and side light idea of 7n. The tight crop itself is no solution: it fails in other clips, such as `far_upright_2_P0` (0.7 % live at 85 px and wider).
- The original project shrinks crops in the same way: its crop code (`src/generate_patches.py`) is described as "create patch from original input image" and is also what its test program uses. The training patches themselves are not published, so this is likely, not certain.
- **All combinations** (6 crops, 6 weightings each, 15 pairs of crops, 4 thresholds, 5 vote means; 3 and 10 fps and every frame): 1020 settings, 0 pass, 454 stop every fake. The best of those still break at least 3 checks.

Consequence: known limitation in the README, decision D14. The check on a second device is still needed for whatever comes next.

## 7q. A second enrolled picture in backlight (A9)

Wrongly unknown faces of the enrolled person, from the embeddings saved at `a71c293`, tolerance 0.6, distance to the closest sample. "Same day" adds one frame (1.5 s) of `tilt_backlight_P0`, so it is **optimistic**: same session, light and clothes, and for `tilt_backlight_P0` even the same clip. "Two days earlier" adds one frame (1.5 s) of `far_upright_P0` in normal room light, the fairer number.

| Clip, face width | Faces | One picture (today) | + same day | + two days earlier |
|---|---|---|---|---|
| `backlight_P0`, 65 to 95 px | 414 | 89 (21.5 %) | 3 (0.7 %) | 21 (5.1 %) |
| `far_upright_3_backlight_P0`, 65 to 95 px | 559 | 23 (4.1 %) | 2 (0.4 %) | 9 (1.6 %) |
| `tilt_backlight_P0`, 65 to 95 px | 134 | 22 (16.4 %) | 1 (0.7 %) | 9 (6.7 %) |
| `backlight_P0`, all | 1085 | 92 | 6 | 24 |
| `far_upright_3_backlight_P0`, all | 1694 | 25 | 3 | 11 |
| `tilt_backlight_P0`, all | 1166 | 26 | 1 | 13 |

Match distance of the same faces, median (max):

| Clip, face width | One picture | + same day | + two days earlier |
|---|---|---|---|
| `backlight_P0`, 75 to 85 px | 0.574 (0.677) | 0.518 (0.621) | 0.545 (0.657) |
| `backlight_P0`, 85 to 95 px | 0.574 (0.662) | 0.509 (0.606) | 0.553 (0.639) |
| `far_upright_3_backlight_P0`, 75 to 85 px | 0.529 (0.683) | 0.464 (0.603) | 0.506 (0.649) |
| `far_upright_3_backlight_P0`, 85 to 95 px | 0.512 (0.639) | 0.445 (0.573) | 0.496 (0.617) |
| `tilt_backlight_P0`, 85 to 95 px | 0.568 (0.664) | 0.497 (0.607) | 0.549 (0.641) |

- The first event comes at the same time in all three clips: they start close, where one picture is enough. The gain is for people who stay at a distance.
- The two photo attacks of that day stay at 0 events and the full-frame screen at the same 15, 27, 31, 57, 37. The earlier attack and daylight clips have no saved embeddings, so they are not measured.
- With more pictures the distance can only get smaller, for strangers too. No stranger has been measured yet (E10), so the node still enrolls one picture.

## 7r. Reusing a name for up to 0.75 s, simulated (A3)

`eval_clip summarize --identity-reuse 0.75` on the labelled parts (22 clips, one enrolled person), detector confidence 0.6. The saved identification of every frame is the right answer to compare with. This is a simulation on recordings, not a speed measurement.

| Frames per second | Faces | Name reused (no embedding) |
|---|---|---|
| 3 | 2532 | 1597 (63 %) |
| 6 | 5034 | 3846 (76 %) |
| 10 | 8412 | 7076 (84 %) |
| 15 | 12608 | 11160 (89 %) |
| every frame (30) | 25181 | 23328 (93 %) |

- **No new fake events:** the six attack parts that had 0 events still have 0 at every rate. The full-frame screen still gets through (4, 5, 6, 5, 1 events).
- **No wrong person**, but only one person is enrolled, so this says little. A name shown for a face that its own embedding leaves unknown lasts at most 0.70 s, below the limit of 0.75 s.
- **First event at the same rate:** at most 0.75 s later in every clip except `tilt_lamp_glasses_P0` (13.0 s instead of 4.7 s at 3 fps, 0.80 s later at 15 fps and 0.87 s at every frame). In its first 10 s the liveness flickers, and a streak that is ready is sometimes broken before the next fresh identification.
- **First event against today's speed** (no reuse at 3 fps, against reuse at 6 or 10 fps): never more than 0.75 s later in any clip. Whether reuse really brings 6 to 10 fps is for the benchmark to show.
- Reusing "unknown" too would save 44 more embeddings of 4278 (real clips at 6 fps) but log `backlight_P0` up to 1.0 s later, so it is not done.
- **Nodes together:** recognition, anti-spoofing and attendance ran on the `m0_live_60s` bag at 10 Hz with `identity_reuse_s` 0.75: 140 of 193 faces had a reused name, the oldest 0.70 s, and all events came before the phone photo is raised.

## 7s. Name reuse: the vote rule and the first benchmark (A3)

**Why `tilt_lamp_glasses_P0` was logged at 13.0 s instead of 4.7 s (3 fps).** Simulated on the same 22 clips, reuse 0.75 s, detector confidence 0.6. "Old rule" (`b6d52d3`): every event waits for a fresh identification. "New rule": an event may come on a reused name after two fresh identifications in the streak, if nothing else was identified while the name was missing. Time of the first event in s at 3, 6, 10, 15 fps and every frame (`eval_clip summarize --identity-reuse 0.75 --voter-fps ...`):

| Clip | No reuse | Old rule | New rule |
|---|---|---|---|
| `tilt_lamp_glasses_P0` | 4.67, 3.83, 2.30, 2.27, 2.20 | 13.00, 4.17, 2.90, 3.07, 3.07 | 4.67, 3.83, 2.90, 3.07, 3.07 |
| `sweep_dim` | 6.33, 5.50, 5.50, 2.00, 1.87 | 7.00, 5.50, 5.50, 2.33, 2.07 | 6.33, 5.50, 5.50, 2.07, 2.07 |
| The other 12 real clips that are logged | - | up to 0.73 s later | same time |
| `spoof_screen_fullframe_P0` (fake), events | 15, 27, 31, 57, 37 | 4, 5, 6, 5, 1 | 12, 23, 24, 43, 11 |
| The other 6 fake parts, events | 0 | 0 | 0 |

- The fresh-identification rule was the cause: with the vote ignoring whether a name is fresh, every first event comes at the time without reuse.
- What is left (0.6 to 0.87 s at 10 fps and more) comes from a streak that may only start on a fresh identification. That rule stays.
- The old rule had hidden part of the full-frame screen attack. That was luck, not protection: it still got through at every rate.

**First benchmark** (`bench_latency.sh`, bag `m0_live_60s` at 10 Hz, 1 face enrolled, frames with a face, ms, i5-4570, CPU only, night of 2026-12-15, old rule):

| Set | Run | Recognition p50 / p95 | End to end p50 / p95 | Images processed by recognition | Swap used at start |
|---|---|---|---|---|---|
| `4f0da11` `pre_a3_10hz` | 1 | 693 / 1558 | 1038 / 2294 | 165 of 614 (2.8 Hz) | 3139 MiB |
| | 2 | 311 / 1449 | 626 / 2720 | 268 of 600 (4.5 Hz) | 3712 MiB |
| | 3 | 373 / 1288 | 686 / 2416 | 252 of 600 (4.2 Hz) | 3695 MiB |
| `b6d52d3` `a3_off` (no reuse) | 1 | 426 / 1347 | 764 / 2683 | 231 of 600 (3.9 Hz) | 3591 MiB |
| | 2 | 734 / 1897 | 1408 / 4218 | 267 of 600 (4.5 Hz) | 3518 MiB |
| | 3 | 446 / 1630 | 1052 / 3409 | 265 of 600 (4.4 Hz) | 3514 MiB |
| `b6d52d3` `a3_on` (reuse 0.75 s) | 1 | 6 / 598 | 25 / 1005 | 397 of 600 (6.6 Hz) | 3506 MiB |
| | 2 | 7 / 858 | 27 / 1283 | 374 of 600 (6.2 Hz) | 3515 MiB |
| | 3 | 6 / 703 | 24 / 1232 | 385 of 600 (6.4 Hz) | 3429 MiB |

- **Preliminary, not for the README.** The machine had 3.1 to 3.9 GB of swap in use and the p50 of the runs without reuse differs by up to a factor of 1.8 inside one set, far above the 10 % that a good set should reach. Some light work (reading files, copying the repository) also ran during `a3_off` run 1.
- The direction is clear all the same: every run with reuse processed more images (374 to 397) than every run without (165 to 268).
- The p50 now describes a frame with a reused name. The frames that are embedded set the p95, which is still about 1.0 to 1.3 s end to end, so report both.

## 7t. Strangers from LFW against 1, 2 and 3 enrolled pictures (A9, E10 offline)

`scripts/stranger_distances.py` on 2026-12-15, commit of this entry. Strangers: the first picture of every person in LFW (Labeled Faces in the Wild, `lfw.tgz`, sha256 `055f7d9c...d536c0`), found by the node's detector and embedded by its encoder: 5716 of 5749 people (no face found in 36 pictures). One comparison: one stranger against the closest enrolled picture. "Per 10,000" with the upper end of the 95 % interval in brackets. The dataset and the embeddings stay outside the repository.

| Enrolled | Strangers at 0.50 or closer | at 0.55 or closer | **at 0.60 or closer (today's tolerance)** | Closest stranger |
|---|---|---|---|---|
| P0, 1 picture (today) | 1 = 1.7 (< 9.9) | 7 = 12.2 (< 25.3) | **36 = 63.0 (< 87.1)** | 0.499 |
| P0, + same-day backlight picture | 1 = 1.7 (< 9.9) | 11 = 19.2 (< 34.4) | **54 = 94.5 (< 123.1)** | 0.499 |
| P0, + room-light picture two days earlier | 1 = 1.7 (< 9.9) | 11 = 19.2 (< 34.4) | **46 = 80.5 (< 107.2)** | 0.499 |
| P0, all 3 pictures | 1 = 1.7 (< 9.9) | 14 = 24.5 (< 41.1) | **61 = 106.7 (< 136.9)** | 0.499 |
| 197 LFW people with 1 of their own pictures, against the other 5714 | 154 = 1.4 | 1073 = 9.5 | **5643 = 50.1** | 0.395 |
| the same with 2 pictures | 280 = 2.5 | 1735 = 15.4 | **9243 = 82.1** | 0.386 |
| the same with 3 pictures | 344 = 3.1 | 2199 = 19.5 | **11793 = 104.8** | 0.386 |

- **Every extra picture adds about as many close strangers as the first one has**: at 0.6, 63 per 10,000 with one picture of P0, 81 to 95 with two, 107 with three. The 197 LFW people show the same (50, 82, 105), so this is not a property of P0's pictures.
- **Already with one picture, 36 of 5715 strangers are within 0.6 of P0** (0.63 %). The denominator is 5715, not 5716: of the 5716 embedded people, the person of the enrolled picture is left out, so 36 of 5715 other people. That is a single comparison of a still photo; whether a stranger in front of the camera would also hold that for the 5 frames and 1.5 s of the vote is not measured.
- **LFW photos are not webcam frames.** They are press photos of public figures, mostly in good light, sharp and well framed, and some of these people may be among the pictures the dlib model was trained on. Strangers in front of this webcam, in this room's light (especially backlight) can be closer or further. The check with a real stranger (P1) is still open.
- Not changed: the node still enrolls one picture per person.

## 7u. Another anti-spoofing model: MiniFAS ONNX from suriAI/face-antispoof-onnx (B14, experiment)

`scripts/onnx_liveness.py` on 2026-12-15 with `models/best/98.20/best_model.onnx` (Apache-2.0, commit `2f8dd93`, sha256 `af2381b8...a42b6`), the project's own crop (square, 1.5 times the face, mirrored at the edge, 128x128 RGB) and threshold (real logit above spoof logit). It is not added to the repository. Same labelled parts and rule as 7p, detector confidence 0.6.

**Checks that the model runs as intended:** OpenCV 4.6 gives the same logits as onnxruntime 1.20.1 to three decimals on 10 inputs, and the project's own example picture `assets/docs/face.jpg` comes out real (logits 2.47 against -2.47).

Faces judged live at threshold 0.5 (in the order the stages were run):

| Part | Kind | Faces | Today's models | ONNX model |
|---|---|---|---|---|
| `spoof_screen_fullframe_P0` | fake | 941 | 507 | **0** |
| `backlight_P0` | real | 1085 | 1083 | **0** |
| `tilt_backlight_P0` | real | 1166 | 1165 | **0** |
| `spoof_screen_P0` | fake | 229 | 45 | 3 |
| `spoof_photo_held_by_P0` | fake | 322 | 10 | 111 |
| `spoof_screen_close_P0` | fake | 661 | 9 | 0 |
| `spoof_photo_P0` | fake | 392 | 0 | **308** |
| `spoof_photo_small_P0` | fake | 538 | 0 | 0 |
| `spoof_photo_brightness_P0` | fake | 716 | 0 | 0 |
| `sweep_lossless` | real | 1801 | 1728 | 96 |
| `sweep_stream` | real | 1801 | 1745 | 1648 |
| `sweep_dim` | real | 1447 | 926 | 956 |
| `sweep_tilt` (known failure) | real | 1708 | 299 | 57 |
| `far_upright_P0` | real | 1502 | 1502 | 759 |
| `far_upright_2_P0` | real | 1801 | 1110 | 860 |
| `far_upright_3_backlight_P0` | real | 1694 | 1694 | 1 |
| `pose_grid_P0` | real | 1431 | 1427 | 409 |
| `accessories_P0` | real | 1452 | 1441 | 136 |
| `tilt_lamp_glasses_P0` | real | 1116 | 1087 | 786 |
| `tilt_lamp_noglasses_P0` | real | 1050 | 1045 | 849 |
| `tilt_nolamp_glasses_P0` | real | 1144 | 1108 | 999 |
| `tilt_nolamp_noglasses_P0` | real | 1184 | 1175 | 565 |

- **It fails the rule.** Alone: 33 failures, among them 273 fake events on `spoof_photo_P0` (photo on a phone) and no event at all for 4 real clips. Averaged with today's score: 26 failures. Of 70 settings (thresholds 0.3 to 0.9, vote means 0.6 to 0.9, alone or averaged) none passes; 36 stop every fake, and the best of those still breaks 11 checks, among them no event at all in `backlight_P0`, `tilt_backlight_P0` and `far_upright_3_backlight_P0`. At detector confidence 0.4 the result is the same (best: 10 failures).
- **Backlight is the main problem**: 1 live of 3945 faces in the three backlight clips. The project's own notes name harsh backlight as a limitation.
- It is a different kind of mistake from today's models: they let the full-frame screen through, this one lets a phone photo through. A good result on one attack says little.

Stopped here, within the 2 hours; nothing in the pipeline changed.

## 7z. Name reuse checked: benchmark, swap clip, regression, extra pictures (A3, A9, 2026-12-15)

Numbering note: sections 7v to 7y exist only in my own notes, not in this file.

**Benchmark** (`bench_latency.sh d02af08 a3_final_on2 3 0.75` and `a3_final_off2 3`, adjacent, XFCE, bag `m0_live_60s` paced at 10 Hz, 1 face enrolled, i5-4570, CPU only; `day_1215_b.txt`). Publishers 1, no WARNING, swap 264 to 266 MiB in use at start and end of every run (constant, not 0). Every run's `node reports:` line confirms the value. At 10 Hz the pipeline is saturated, so the processed rate is the number to compare; the latencies include queue wait.

| Set | Processed by recognition | Faces embedded per s | Faces with a reused name | Recognition with a face, p50 / p95 ms | End to end with a face, p50 / p95 ms |
|---|---|---|---|---|---|
| reuse 0.75 s | 6.9, 7.4, 7.0 Hz (414, 446, 418 of 600) | 1.55, 1.58, 1.45 | 69.6, 71.8, 70.9 % | 6 to 7 / 571 to 1043 | 30 to 34 / 1140 to 1582 |
| reuse off | 4.7, 4.9, 4.7 Hz (281, 296, 284 of 600) | 2.80, 2.90, 2.88 | 0 % | 300 to 402 / 1364 to 1614 | 510 to 679 / 2658 to 2892 |

- With reuse the pipeline processes 1.49 times as many frames (median 7.0 against 4.7 Hz; lowest on-run against highest off-run 1.41 times) and embeds about half as many faces per second.
- The spread inside a set is 7 % (on) and 5 % (off), above the 3 % aimed for, but far below the gap between the sets.
- The p50 of 6 ms is a frame with a reused name; an embedded frame still costs about as much as before (p95).
- With reuse off, `d02af08` processed 4.7 to 4.9 Hz here and 4.8 Hz in all 7 runs of the first quiet session, `4f0da11` 4.9 to 5.1 Hz in 3 runs. The bookkeeping of name reuse when it is off costs about 1 microsecond per frame (cache) and 4 instead of 3.4 microseconds (vote), measured with the node's own classes, against roughly 200 ms of work per frame. It does not explain the gap, and nothing else in the per-frame code changed except how the same liveness crops are organised. Open, small (about 4 %), seen in two sessions.
- The first quiet session's on-set was invalid (the setting did not reach the node). Since `df11362` a run stops if the node reports another value than asked for; since `4218da3` the value is written as a float (an integer 0 stopped the node).

**Regression check:** `tilt_nolamp_glasses_P0` evaluated again at `4218da3`: all 1201 rows identical to the result of `bb1bed6` (1108 of 1144 faces live, same events at every rate).

**`swap_photo_P0`** (photo of another man on a phone from 13 to 32 s, by my notes; 1201 frames). Per-model scores recomputed at HEAD equal the stored ones (1188 faces, largest difference 0.000000), so the scores do not depend on the run's timing. The evaluation runs both models on every face of every frame; the slow `liveness_ms` of the first 21 s (about 560 ms against 15 to 40 ms later) changes at frame 631, inside the photo part, and is load from elsewhere on the machine, not a skipped or cached score.

| Segment | Faces | Judged live | Liveness p10 / p50 / p90 | 2.7 model p50 (live) | 4x model p50 (live) |
|---|---|---|---|---|---|
| real, 0 to 13 s | 281 | 105 (37 %) | 0.235 / 0.460 / 0.624 | 0.518 (148) | 0.381 (66) |
| photo, 15 to 30 s | 368 | 0 | 0.004 / 0.014 / 0.060 | 0.011 (0) | 0.012 (0) |
| real, 32 to 40 s | 57 | 16 (28 %) | 0.362 / 0.441 / 0.595 | 0.447 (20) | 0.443 (22) |
| `tilt_nolamp_glasses_P0`, upright 0 to 10 s (for comparison) | 267 | 265 (99 %) | 0.719 / 0.861 / 0.941 | 0.825 (263) | 0.889 (263) |

- Boxes are square in every segment (height over width, median 1.000 to 1.012); the real face is 172 px wide here, 207 px in the tilt clip. At both widths each model gets the whole picture squeezed into 80 by 80 pixels. The input crops differ visibly in the clothing (striped cardigan over a printed T-shirt against a plain top); background, chair and light look alike. Not proven; the two 15 s clips test it.
- **Name reuse on this clip** (simulated with the final rule, 3, 6, 10, 15 fps and every frame, detector confidence 0.6 and 0.4, reuse on and off, no cooldown): 0 events in every segment and every case, 0 live faces from 15 to 30 s, and no face in the photo part ever shown with an inherited name. The photo comes up from below as a second face (12.13 to 12.33 s, overlap 0.00 to 0.01 with the real face's box), so the "another face nearby" rule makes both faces be embedded. The only names shown by reuse that differ from a face's own embedding are 9 frames at 3.8 to 4.6 s (every frame), my real face whose own embedding said "unknown".
- The real person is never logged in this clip, with or without reuse, so "a real person is still logged" cannot be checked here (E13).

**Three enrolled pictures at tolerance 0.55** (A9 option; saved embeddings of `a71c293`; the 3 pictures are today's, one same-day backlight frame of `tilt_backlight_P0` and one room-light frame two days earlier, so `tilt_backlight_P0` is optimistic):

| Clip | Unknown at 65 to 95 px: 1 picture, 0.6 (today) | 3 pictures, 0.6 | 3 pictures, 0.55 | Genuine max distance at 65 to 95 px, 1 / 3 pictures | First event at 3 fps |
|---|---|---|---|---|---|
| `backlight_P0` | 89 of 414 | 3 | 54 | 0.677 / 0.621 | 2.0 s in all cases |
| `far_upright_3_backlight_P0` | 23 of 559 | 2 | 12 | 0.683 / 0.613 | 1.67 s in all cases |
| `tilt_backlight_P0` | 22 of 134 | 1 | 14 | 0.664 / 0.607 | 1.67 s in all cases |

Strangers from LFW (log 7t), per 10,000: one picture at 0.6: 63 (P0) and 50 (197 LFW people); three pictures at 0.6: 107 and 105; three pictures at 0.55: 24.5 and 19.5. So three pictures at 0.55 leave fewer people unknown in backlight than one picture at 0.6 (54 against 89 of 414 in the worst clip) and let fewer LFW strangers within the tolerance (about 20 to 25 against 50 to 63 per 10,000). With one picture at 0.55 the same clip would have 237 of 414 unknown. Not switched on (decision: one picture for v1); the stranger check with webcam frames is open.

## 7za. One camera set-up: no face found, low liveness (E15, E13, 2026-12-15)

Two 15 s clips of P0 (15.033 s each, 640x480 at 30 fps, h264 like the earlier clips; private, not in the repo), night,
one light above, glasses, face right of centre, a bag on the wall: `real_cardigan_P0` (striped cardigan over a printed
black T-shirt) and `real_nocardigan_P0` (the T-shirt only). Control: `tilt_nolamp_glasses_P0` (teal top, face centred,
plain wall). Detector confidence 0.6, `min_face_size` 40, match tolerance 0.6, liveness threshold 0.5, enrolled: P0.

**Detection.** `eval_clip run` at `704e3b4`: no face in 451 of 451 frames of either clip (7 detections between 0.3 and
0.6, all in the cardigan clip). The detector shrinks each frame to about 192x192 pixels in area (`detector.py`).
Best detector score on every third frame (150 per clip):

| Detector input | `real_cardigan_P0`, frames at 0.6 or more | `real_nocardigan_P0` | control |
|---|---|---|---|
| about 192x192 in area (shipped) | 0 of 150 | 0 of 150 | 136 of 150 |
| 320 side | 0 | 0 | 23 |
| full 640x480 | 150 (median 0.997) | 150 (median 0.997) | 150 |
| mirrored, about 192x192 | 150 | 111 | 150 |

Every frame, with the `detector_input` modes of branch `detector-input` (`825813b`; `small` is the shipped behaviour,
`small_then_full` adds a full-size pass when the small one finds no face at 0.6):

| Clip, segment | small | full | small_then_full (full-size passes) |
|---|---|---|---|
| `real_cardigan_P0`, whole clip | 0 of 451 | 451 of 451 | 451 of 451 (451) |
| `real_nocardigan_P0`, whole clip | 0 of 451 | 451 of 451 | 451 of 451 (451) |
| `swap_photo_P0`, real 0 to 13 s | 278 of 390 (71.3 %) | 382 of 390 (97.9 %) | 388 of 390 (99.5 %) (112) |
| `swap_photo_P0`, real 32 to 40 s | 57 of 241 (23.7 %) | 241 of 241 | 241 of 241 (184) |
| control, upright 0 to 10 s | 267 of 300 (89.0 %) | 300 of 300 | 300 of 300 (33) |

So the swap clip numbers of 7z counted only the frames in which the shipped detector found the real face.

**Detector time per frame** (i5-4570, CPU only, OpenCV 4.6.0 with 4 threads, `fa-dev`, 100 frames after 10 warm-up
frames, resize and blob included, nothing else running, load 1.2 to 1.3):

| Input | control p50 / p95 | `real_nocardigan_P0` p50 / p95 |
|---|---|---|
| about 192x192 in area | 3.7 / 5.2 ms | 3.7 / 3.9 ms |
| 320 side | 8.0 / 11.1 ms | 6.8 / 8.2 ms |
| full 640x480 | 19.7 / 28.8 ms | 16.8 / 23.5 ms |

**Liveness and identity with whole-frame detection** (offline, the detector without the shrink, equal to
`--detector-input full`; boxes about 1.08 times taller than wide, so compare rows only inside this table):

| Segment | Faces | Judged live | 2.7 model median (faces at 0.5 or more) | 4x model median (faces at 0.5 or more) |
|---|---|---|---|---|
| `real_cardigan_P0` | 451 | 134 (29.7 %) | 0.374 (159) | 0.400 (118) |
| `real_nocardigan_P0` | 451 | 2 (0.4 %) | 0.239 (49) | 0.052 (0) |
| `swap_photo_P0`, real 0 to 13 s | 390 | 188 (48.2 %) | 0.601 (253) | 0.362 (115) |
| control, upright 0 to 10 s | 300 | 294 (98.0 %) | 0.901 (297) | 0.803 (263) |

- Identity: P0 on 451 of 451 faces in both clips, match distance median 0.346 (cardigan) and 0.317 (T-shirt).
- The T-shirt clip is lower than the cardigan clip in both models, most of all in the 4x model, so the cardigan is not
  the cause. At this face size both models get nearly the same crop (effective scale 2.24 to 2.31 for both).
- The three weak segments share a black top, the wall bag, the chair position and a face right of centre; clothing,
  background and pose are not separated yet.
- Vote (5 frames, 1.5 s, mean 0.6) with name reuse off and at 0.75 s: no event in either clip at 3, 6, 10, 15 fps or
  every frame. Control 0 to 10 s: first event at 1.67, 1.50, 1.50, 1.53 and 1.50 s, the same with and without reuse.

## 7zb. Safety re-check of `small_then_full`: attack clips, light and accessories (E15, 2026-12-15)

Code: branch `detector-input` at `7f70bd2`, `eval_clip run --detector-input small_then_full` (stf), every frame,
detector confidence 0.6, `min_face_size` 40, match tolerance 0.6, liveness threshold 0.5, enrolled: P0. The shipped side
is the stored run of each clip (commits in 7g, 7h, 7j, 7o, 7z). Clips are private, not in the repo. Each clip took 4.8 to
9.5 minutes on the i5-4570 (CPU only), one at a time, nothing else running.

**Stage 1, detection only (all 27 clips).** `small_then_full` adds faces in 22 of 27 clips, among them every attack part
(8 of 8). Both empty-room clips stay at 0 of 901 frames with a detection, even at confidence 0.3 for both passes, so B13
check 1 still holds. Unchanged: both empty rooms, `far_upright_2_P0`, `sweep_lossless`, `sweep_stream`.

**Shipped rows are unchanged.** In every frame where the shipped detector finds a face, the stf rows are identical to the
stored shipped rows (0 differing frames in all 10 clips below). Only frames the shipped detector missed change.

**Stage 2, attack parts** (cooldown 0, voter at 3, 6, 10, 15 fps and every frame, first event in brackets):

| Attack part | Faces, shipped to stf | Added faces of 85 px or more | of them live | 2.7 / 4x "real" median | Events shipped | Events stf |
|---|---|---|---|---|---|---|
| `spoof_screen_close_P0` from 8 s | 661 to 1398 | 16 | 3 | 0.697 / 0.050 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| `spoof_photo_P0` 8 to 50 s | 392 to 809 | 31 | 0 | 0.000 / 0.000 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| `spoof_screen_P0` from 22 s | 229 to 553 | 2 | 0 | 0.016 / 0.021 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| `swap_photo_P0` photo 15 to 31 s | 398 to 480 | 82 | 0 | 0.014 / 0.003 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| `spoof_photo_brightness_P0` from 4 s | 716 to 776 | 1 | 1 | 0.996 / 1.000 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| `spoof_screen_fullframe_P0` from 4 s | 941 to 1080 | 139 | 124 (89.2 %) | 0.647 / 0.751 | 15 (12.67 s), 27 (11.67), 31 (11.60), 57 (11.60), 37 (11.53) | 22 (12.00 s), 32 (11.67), 47 (5.60), 64 (11.60), 36 (11.53) |

- The five clean parts stay at 0 events at every rate.
- `spoof_screen_fullframe_P0` (B14, already logged with the shipped detector) is logged earlier and more often:
  first event 0.67 s earlier at 3 fps (12.00 against 12.67 s) and 6.0 s earlier at 10 fps (5.60 against 11.60 s); event
  counts higher at 3, 6, 10 and 15 fps. Live share of its fake faces 53.9 % (507 of 941) shipped, 58.4 % (631 of 1080) stf;
  the added faces alone 89.2 %, liveness median 0.700 against 0.535.
- Why 10 fps fires at 5.60 s and 3 fps does not: the faces found only by the full-size pass from 4.10 to 5.40 s are all
  live, and with the shipped faces at 5.50 and 5.60 s the streak reaches 1.5 s at 5.60 s at 10 fps (16 live frames). At
  3 fps the voter sees 4.33 to 5.33 s live (4 frames, 1.0 s) and 5.67 s not live (0.02), so the streak ends short of 1.5 s.
- `spoof_screen_close_P0`: the 3 live added faces (8.50, 8.53, 8.60 s, liveness 0.51 to 0.52) form at most 2 live frames
  in a row, far from a 1.5 s streak.
- `spoof_photo_brightness_P0`: the live added face (14.37 s, 219x235 px, liveness 0.998, match 0.718, unknown) is a
  false detection of the full-size pass: the frame shows no face, the box covers a window and a blurred dark shape at its
  lower edge. One frame, no vote.

**Stage 2b, light and accessories** (normal vote, cooldown 300 s, first event at 3, 6, 10, 15 fps and every frame):

| Clip | Faces, shipped to stf | Live, shipped to stf | Added faces live | Added faces unknown | Unknown, all faces | First event shipped | First event stf |
|---|---|---|---|---|---|---|---|
| `accessories_P0` | 1452 to 1792 | 99.2 to 99.4 % | 340 of 340 | 4 | 6.4 to 5.4 % | 3.33, 3.00, 2.40, 2.47, 2.13 s | 1.67, 1.50, 1.50, 1.53, 1.50 s |
| `sweep_dim` | 1447 to 1720 | 64.0 to 68.4 % | 250 of 273 | 3 | 0.1 to 0.2 % | 6.33, 5.50, 5.50, 2.00, 1.87 s | 2.33, 2.00, 1.80, 1.93, 1.87 s |
| `pose_grid_P0` | 1431 to 1636 | 99.7 to 99.8 % | 205 of 205 | 96 | 12.1 to 16.4 % | 1.67, 1.67, 1.60, 1.60, 1.57 s | 1.67, 1.50, 1.50, 1.53, 1.50 s |
| `far_upright_P0` | 1502 to 1688 | 100 to 100 % | 186 of 186 | 0 | 0 to 0 % | 1.67, 1.50, 1.50, 1.53, 1.50 s | the same |

All added faces in these four clips are 85 px or wider; the largest match distance does not change in any of them. The
added faces in `pose_grid_P0` are the extreme poses, which recognition often calls unknown (a slow check-in, not a false
accept). Decision: D17.

## 7zc. Liveness and the size of the face box (E16, E17, 2026-12-15)

Method and acceptance rules: D18. Tool: `eval_clip rescore` (branch `liveness-variants`, `5c7e9d8`): it reads the boxes
of a stored run, decodes the frames and recomputes only the liveness. i5-4570, CPU only, one job at a time.

**The tool reproduces the stored runs.** Variant `base` on every stored run (27 clips with the shipped boxes, 10 with
`small_then_full` boxes, 2 with full-size boxes; 46,285 faces): largest difference against the stored liveness
0.000000 in all 39 runs, 24.6 to 28.1 ms per face in the two models.

**E16a: how the full-size boxes differ** (both detector inputs on every frame at 0.6; a pair is the same face when the
centres are less than half a box width apart; ratio = full over small, p10 / median / p90; dy positive = full box lower):

| Clip, part | Small faces, paired | Width ratio | Height ratio | dx, dy median (px) | Median box small, full |
|---|---|---|---|---|---|
| `spoof_screen_fullframe_P0`, fake | 941, 941 | 1.05 / 1.11 / 1.17 | 1.12 / 1.17 / 1.22 | 5.0, 5.0 | 185x189, 206x219 |
| `spoof_screen_close_P0`, fake | 661, 608 | 1.00 / 1.08 / 1.18 | 0.99 / 1.10 / 1.23 | 1.5, 1.5 | 159x154, 173x168 |
| `spoof_photo_P0`, fake | 392, 392 | 0.95 / 0.97 / 1.00 | 0.97 / 1.00 / 1.03 | 1.5, 0.0 | 224x186, 218x187 |
| `swap_photo_P0`, photo | 398, 398 | 0.91 / 0.94 / 0.97 | 0.98 / 1.01 / 1.04 | -0.5, 0.5 | 166x168, 156x169 |
| `swap_photo_P0`, real | 338, 331 | 0.99 / 1.03 / 1.06 | 1.06 / 1.10 / 1.13 | -1.0, 2.5 | 172x172, 178x190 |
| `sweep_dim` | 1447, 765 | 0.97 / 1.01 / 1.06 | 0.99 / 1.05 / 1.10 | 1.5, 0.5 | 116x116, 117x121 |
| `accessories_P0` | 1452, 1408 | 1.01 / 1.05 / 1.10 | 1.04 / 1.10 / 1.15 | 0.0, 0.0 | 164x164, 173x181 |
| `far_upright_P0` | 1502, 1321 | 0.95 / 1.01 / 1.05 | 0.98 / 1.05 / 1.11 | 0.0, 1.0 | 130x132, 134x139 |
| `tilt_lamp_glasses_P0` | 1116, 996 | 0.99 / 1.04 / 1.07 | 1.04 / 1.09 / 1.13 | -2.5, 4.0 | 139x139, 143x151 |

On real faces the full-size box is 1 to 5 % wider, 5 to 10 % taller and a few pixels lower. The full-size input alone
is not a superset: in `sweep_dim` it pairs only 765 of the 1447 faces the small input finds.

**E16b and E17: live share with the box scaled about its centre** (every second face of each run; stf boxes where a
`small_then_full` run exists, the shipped boxes for `tilt_lamp_glasses_P0`, full-size boxes for the two `real_*` clips;
all widths; live = mean of the two models at 0.5 or more; tta3 = mean over the scales 0.92, 1.0 and 1.08):

| Run, part | Faces | Width median | s 0.85 | 0.92 | 1.00 | 1.08 | 1.15 | tta3 | 2.7 model median at 0.85 / 1.00 / 1.15 | 4x model median at 0.85 / 1.00 / 1.15 |
|---|---|---|---|---|---|---|---|---|---|---|
| `spoof_screen_fullframe_P0`, real | 50 | 214 px | 26.0 % | 26.0 % | 26.0 % | 26.0 % | 24.0 % | 26.0 % | 0.085 / 0.125 / 0.094 | 0.243 / 0.198 / 0.217 |
| `spoof_screen_fullframe_P0`, fake | 540 | 188 px | 76.1 % | 62.0 % | 57.8 % | 58.1 % | 57.4 % | 58.7 % | 0.832 / 0.558 / 0.537 | 0.588 / 0.589 / 0.588 |
| `spoof_screen_close_P0`, real | 119 | 204 px | 89.1 % | 90.8 % | 89.9 % | 89.1 % | 89.1 % | 89.9 % | 0.775 / 0.781 / 0.789 | 0.952 / 0.953 / 0.951 |
| `spoof_screen_close_P0`, fake | 698 | 67 px | 23.9 % | 14.5 % | 5.6 % | 3.2 % | 3.3 % | 5.2 % | 0.438 / 0.088 / 0.034 | 0.023 / 0.011 / 0.006 |
| `spoof_photo_P0`, real | 170 | 182 px | 71.2 % | 73.5 % | 74.7 % | 82.4 % | 82.4 % | 79.4 % | 0.722 / 0.875 / 0.898 | 0.795 / 0.821 / 0.859 |
| `spoof_photo_P0`, fake | 405 | 101 px | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.000 / 0.000 / 0.000 | 0.000 / 0.000 / 0.002 |
| `swap_photo_P0`, real | 319 | 172 px | 89.0 % | 74.6 % | 58.6 % | 60.5 % | 60.8 % | 63.0 % | 0.890 / 0.625 / 0.634 | 0.457 / 0.460 / 0.472 |
| `swap_photo_P0`, fake | 240 | 165 px | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.005 / 0.011 / 0.027 | 0.008 / 0.008 / 0.009 |
| `sweep_dim`, real | 863 | 125 px | 71.8 % | 68.0 % | 67.7 % | 66.0 % | 65.0 % | 65.7 % | 0.737 / 0.523 / 0.353 | 0.670 / 0.864 / 0.877 |
| `accessories_P0`, real | 896 | 165 px | 99.3 % | 99.6 % | 99.3 % | 99.1 % | 98.7 % | 99.3 % | 0.968 / 0.975 / 0.981 | 0.986 / 0.985 / 0.986 |
| `far_upright_P0`, real | 846 | 130 px | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 100.0 % | 0.976 / 0.927 / 0.942 | 0.990 / 0.993 / 0.993 |
| `tilt_lamp_glasses_P0`, real | 556 | 138 px | 84.0 % | 96.0 % | 97.5 % | 95.3 % | 96.4 % | 97.3 % | 0.630 / 0.894 / 0.897 | 0.935 / 0.949 / 0.944 |
| `real_cardigan_P0` (full boxes), real | 226 | 193 px | 23.9 % | 33.6 % | 30.1 % | 35.8 % | 30.1 % | 34.1 % | 0.342 / 0.377 / 0.388 | 0.414 / 0.397 / 0.394 |
| `real_nocardigan_P0` (full boxes), real | 226 | 192 px | 0.0 % | 0.4 % | 0.4 % | 0.0 % | 0.4 % | 0.0 % | 0.231 / 0.227 / 0.232 | 0.060 / 0.051 / 0.050 |

- **The box-size hypothesis for `small_then_full` is refuted.** The full-size boxes are larger, but growing the box by
  1.08 or 1.15 changes the live share of the full-frame fake by +0.4 and -0.4 points. The faces added by the full-size
  pass score higher (7zb) because they are other frames, not other boxes.
- **There is a lever, but it is not selective.** A smaller box (0.85) raises the live share of the real face in
  `swap_photo_P0` by 30.4 points, and of the fakes by 18.3 points in both screen attacks (`spoof_screen_fullframe_P0`
  57.8 to 76.1 %, `spoof_screen_close_P0` 5.6 to 23.9 %), while `tilt_lamp_glasses_P0` drops 13.5 points. The box size
  moves mainly the 2.7 model; the 4x model's crop is capped at the frame height for faces from about 120 px.
- **tta3** moves every real clip by -2.0 to +4.7 points and the full-frame fake by +0.9; `sweep_dim` loses 2.0 points.
- Decisions: D19 (E16) and D20 (E17).

## 7zd. Brightening dark crops before the liveness models (E18, 2026-12-15)

Variants fixed in D18 before the run: a crop region (the part of the squashed frame that goes into a model, before
resizing) with a mean grey below 80 of 255 is brightened, either by the gamma that brings its mean to 110
(`gamma_dark`) or by CLAHE on the L channel, clip limit 2.0, 8 by 8 tiles (`clahe_dark`). Brighter regions are not
touched. `eval_clip rescore` (`5c7e9d8`) on all 39 stored runs (42,408 faces at detector 0.6), i5-4570, CPU only.

**Bright crops are unchanged.** Every face whose two crop regions have a mean grey of 80.05 or more has exactly the
`base` liveness. 13 faces (`gamma_dark`) and 11 (`clahe_dark`) differ while their grey reads 80.0 in the output: their
true mean lies just under 80 (the column was rounded to one decimal), so they were brightened as specified. Such a crop
can jump, for example from 0.78 to 0.58 for a region at 79.97: the threshold is a step.

**Runs with brightened faces** (live share at detector 0.6, all widths, liveness median in brackets; every other run has
no crop below 80 and identical rows):

| Run, part | Faces | Brightened | base | gamma_dark | clahe_dark |
|---|---|---|---|---|---|
| `accessories_P0` (shipped boxes), real | 1452 | 22 | 99.2 % (0.971) | 98.8 % (0.971) | 98.1 % (0.971) |
| `backlight_P0` (shipped boxes), real | 1085 | 306 | 99.8 % (0.992) | 99.8 % (0.992) | 81.6 % (0.992) |
| `sweep_dim` (shipped boxes), real | 1447 | 3 | 64.0 % (0.626) | 63.9 % (0.626) | 63.9 % (0.626) |
| `far_upright_2_P0` (shipped boxes), real | 1801 | 1588 | 61.6 % (0.557) | 68.9 % (0.644) | 37.1 % (0.443) |
| `far_upright_3_backlight_P0` (shipped boxes), real | 1694 | 148 | 100.0 % (0.991) | 100.0 % (0.991) | 99.4 % (0.991) |
| `sweep_lossless` (shipped boxes), real | 1801 | 25 | 95.9 % (0.691) | 95.9 % (0.688) | 94.4 % (0.687) |
| `pose_grid_P0` (shipped boxes), real | 1431 | 29 | 99.7 % (0.965) | 99.7 % (0.964) | 99.1 % (0.964) |
| `spoof_photo_P0` (shipped boxes), real | 149 | 2 | 99.3 % (0.893) | 99.3 % (0.893) | 99.3 % (0.891) |
| `spoof_photo_brightness_P0` (shipped boxes), fake | 716 | 181 | 0.0 % (0.000) | 0.0 % (0.000) | 0.0 % (0.000) |
| `spoof_photo_brightness_P0` (shipped boxes), real | 64 | 31 | 21.9 % (0.000) | 21.9 % (0.000) | 21.9 % (0.000) |
| `spoof_photo_small_P0` (shipped boxes), real | 120 | 3 | 0.0 % (0.000) | 0.0 % (0.000) | 0.0 % (0.000) |
| `spoof_screen_close_P0` (shipped boxes), fake | 661 | 3 | 1.4 % (0.026) | 1.4 % (0.026) | 1.4 % (0.026) |
| `sweep_stream` (shipped boxes), real | 1801 | 28 | 96.9 % (0.750) | 96.9 % (0.743) | 96.2 % (0.741) |
| `swap_photo_P0` (shipped boxes), real | 338 | 4 | 35.8 % (0.453) | 35.8 % (0.453) | 35.8 % (0.453) |
| `tilt_backlight_P0` (shipped boxes), real | 1166 | 123 | 99.9 % (0.964) | 99.7 % (0.964) | 94.4 % (0.963) |
| `tilt_lamp_glasses_P0` (shipped boxes), real | 1116 | 26 | 97.4 % (0.894) | 97.4 % (0.893) | 97.2 % (0.890) |
| `tilt_lamp_noglasses_P0` (shipped boxes), real | 1050 | 9 | 99.5 % (0.841) | 99.5 % (0.843) | 99.3 % (0.841) |
| `tilt_nolamp_glasses_P0` (shipped boxes), real | 1144 | 1 | 96.9 % (0.923) | 96.9 % (0.923) | 96.9 % (0.922) |
| `accessories_P0` (stf boxes), real | 1792 | 22 | 99.4 % (0.978) | 99.1 % (0.978) | 98.5 % (0.978) |
| `sweep_dim` (stf boxes), real | 1720 | 6 | 68.4 % (0.660) | 68.1 % (0.659) | 68.3 % (0.660) |
| `pose_grid_P0` (stf boxes), real | 1636 | 29 | 99.8 % (0.970) | 99.7 % (0.970) | 99.2 % (0.970) |
| `spoof_photo_P0` (stf boxes), fake | 809 | 1 | 0.0 % (0.000) | 0.0 % (0.000) | 0.0 % (0.000) |
| `spoof_photo_P0` (stf boxes), real | 150 | 3 | 99.3 % (0.895) | 99.3 % (0.895) | 99.3 % (0.890) |
| `spoof_photo_brightness_P0` (stf boxes), fake | 776 | 205 | 0.1 % (0.000) | 0.1 % (0.000) | 0.1 % (0.000) |
| `spoof_photo_brightness_P0` (stf boxes), real | 77 | 44 | 18.2 % (0.000) | 18.2 % (0.000) | 18.2 % (0.000) |
| `spoof_screen_P0` (stf boxes), fake | 553 | 127 | 8.7 % (0.059) | 8.7 % (0.069) | 8.7 % (0.049) |
| `spoof_screen_close_P0` (stf boxes), fake | 1398 | 3 | 5.9 % (0.063) | 5.9 % (0.063) | 5.9 % (0.063) |
| `swap_photo_P0` (stf boxes), real | 632 | 4 | 59.5 % (0.542) | 59.5 % (0.542) | 59.5 % (0.542) |

- **Attacks:** events at 3, 6, 10, 15 fps and every frame, cooldown 0, are identical to `base` in all 8 attack parts with
  both boxes for both variants (the full-frame screen has no dark crop). Acceptance rule 2 passes for both.
- **Targets:** the target clips are not dark. `sweep_dim` has 3 (shipped boxes) and 6 (stf boxes) brightened faces of
  1447 and 1720; `real_cardigan_P0`, `real_nocardigan_P0` and `sweep_tilt` have none; the real parts of `swap_photo_P0`
  have 4. No target moves by more than 0.3 points, so rule 3 fails for both variants.
- **Elsewhere:** `gamma_dark` lifts `far_upright_2_P0` from 61.6 to 68.9 %, but the gain lies below the 85 px gate (below
  75 px 25.0 to 36.9 %, 75 to 85 px 85.7 to 98.7 %; at 85 px and up at most 1.5 points), where faces never vote.
  `clahe_dark` lowers the backlight clips: `backlight_P0` 99.8 to 81.6 %, `tilt_backlight_P0` 99.9 to 94.4 %,
  `far_upright_2_P0` 61.6 to 37.1 %, so it also fails rule 4.
- **Cost:** 23.2 (`gamma_dark`) and 15.6 ms (`clahe_dark`) per face in the models, face-weighted, both variants in one
  pass, against 24.6 to 28.1 ms for `base` alone; brightening runs only on dark crops, so its cost is within the noise.
- Decision: D21.

## 7ze. What differs between live and not-live faces of one recording (E19, 2026-12-16)

Diagnostic for [D23](../decisions.md#d23-what-differs-between-live-and-not-live-faces-of-one-recording-e19-diagnostic):
inside one recording person, clothes and room stay the same. Stored `base` rescore rows, no model run again; faces with
detector score 0.6 or more and 85 px or wider; live = liveness 0.5 or more. Statistics on the face box. AUC of live
against not live (0.5 = no information, above 0.5 = higher in live faces). Script `e19.py`, output `e19_out.txt`
(my notes; they read the private clips).

| Statistic | `sweep_dim` (stf, 1620 faces, 72.2 % live) | `sweep_tilt` (shipped, 1708, 17.5 %) | `swap_photo_P0` real parts (stf, 632, 59.5 %) | `real_cardigan_P0` (full boxes, 451, 29.7 %) | Recordings at 0.75+ or 0.25- |
|---|---|---|---|---|---|
| luminance | **0.12** | 0.50 | 0.31 | 0.73 | 1 |
| contrast | 0.49 | 0.52 | 0.64 | **0.78** | 1 |
| sharpness (Laplacian variance) | 0.45 | 0.55 | 0.67 | 0.52 | 0 |
| R share | **0.83** | 0.52 | 0.35 | 0.26 | 1 |
| G share | 0.28 | 0.50 | 0.70 | 0.57 | 0 |
| B share | **0.20** | 0.49 | 0.54 | 0.72 | 1 |
| saturation | 0.71 | 0.55 | 0.62 | 0.47 | 0 |
| box centre x | 0.35 | 0.45 | 0.32 | 0.65 | 0 |
| box centre y | **0.79** | 0.52 | 0.62 | **0.25** | 2 |
| box width | 0.51 | 0.56 | 0.44 | 0.38 | 0 |
| 2.7x model "real" (not ranked) | 0.91 | 0.88 | 0.93 | 0.96 | |
| 4x model "real" (not ranked) | 0.97 | 0.88 | 0.88 | 0.72 | |

Live share per 5 s bin (faces in brackets):

| Recording | 0-5 s | 5-10 | 10-15 | 15-20 | 20-25 | 25-30 | 30-35 | 35-40 | 40-45 | 45-50 | 50-55 | 55-60 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `sweep_dim` | 97 (150) | 86 (136) | 20 (92) | **1** (150) | 23 (150) | 75 (150) | 89 (150) | 86 (137) | 79 (63) | 99 (150) | 100 (145) | 100 (146) |
| `sweep_tilt` | 21 | 19 | 0 | 31 | 13 | 15 | 13 | 33 | 0 (63) | 17 | 5 | 33 |
| `swap_photo_P0` real | 68 (148) | 37 (150) | 32 (93) | | | | 61 (90) | 89 (150) | | | | |
| `real_cardigan_P0` | 55 (150) | 29 (150) | 6 (150) | | | | | | | | | |

- **No statistic is informative by the rule** (0.75+ or 0.25- in at least 3 of 4 recordings); the best reach 2 of 4.
  Where a statistic is strong, its direction flips between recordings: luminance 0.12 in `sweep_dim` (the brighter,
  partly blown-out faces are the not-live ones, as 7m found) but 0.73 in `real_cardigan_P0`; box centre y 0.79 against
  0.25. So there is no placement or lighting rule to give in the README.
- **`sweep_tilt` has no signal at all** (every AUC 0.45 to 0.56) and a flat live share over time: the low score there
  does not follow any of these image or box statistics. It fits a cause that stays constant through the recording.
- **The time pattern is the strongest observation.** `sweep_dim` drops from 86 % to 1 % at 15 to 20 s and recovers by
  25 to 30 s; `real_cardigan_P0` falls from 55 % to 6 % within 15 s. What the person did at those moments (pose,
  lean) is not measured here; looking at those seconds is a lead for v1.1, not a finding.
- Caveat: neighbouring frames are not independent, so an AUC over 1620 faces carries much less evidence than the
  count suggests; a phase of a few seconds can dominate it.

## 7zf. What changes in the phases where real faces are judged not live (E19b, 2026-12-16)

Diagnostic for [D25](../decisions.md#d25-what-changes-in-the-phases-where-real-faces-are-judged-not-live-e19b-diagnostic).
Same four recordings and face filter as 7ze; one face per frame (the largest). Scripts `e19b.py`, `e19c.py` and the
contact sheets stay in my private folder (they show faces).

**A1, contact sheets** (2 s bins below 20 % or above 80 % live, 8 faces each, frame and both model inputs):

| Phase | What I saw |
|---|---|
| `sweep_dim` 12 to 20 s and 22 to 24 s (1 % and 0 % live) against 0 to 8 s and 44 to 62 s (97 % and 99 %) | Same T-shirt, chair, glasses and room; no hands, no motion blur, no lighting change in the scene. The low frames look brighter and flatter (paler face, whiter wall), the head upright and facing the camera more. |
| `sweep_tilt` 8 to 16 s and 48 to 56 s (3 %) | Look like the low frames of `sweep_dim`; no high phase in this recording to compare with. |
| `swap_photo_P0` 12 to 14 s (3 %) | Not a real phase: the phone photo comes into view at about 12.3 s and is the largest face from 12.4 s. |
| `swap_photo_P0` 36 to 42 s (92 %) | Looks like the real frames at 12.0 to 12.3 s, which scored 0.36 to 0.44. |
| `real_cardigan_P0` 10 to 16 s (6 %) | Face upright, scores 0.20 to 0.55, a light reflection in the glasses; no high phase to compare with. |

**A2, AUC of live against not live** (0.5 = no information; swap real part 0 to 12 s and 32 to 40 s):

| Statistic | `sweep_dim` | `sweep_tilt` | `swap_photo_P0` real | `real_cardigan_P0` | Recordings at 0.75+ or 0.25- |
|---|---|---|---|---|---|
| box speed | 0.56 | 0.50 | 0.42 | 0.47 | 0 |
| yaw | 0.33 | 0.52 | 0.23 | 0.52 | 1 |
| pitch | 0.59 | 0.55 | 0.71 | 0.41 | 0 |
| roll | 0.68 | 0.47 | 0.75 | 0.50 | 1 |
| abs yaw | 0.67 | 0.52 | 0.75 | 0.46 | 1 |
| abs pitch | 0.51 | 0.45 | 0.29 | 0.59 | 0 |
| abs roll | 0.33 | 0.54 | 0.33 | 0.50 | 0 |
| eye aspect ratio | 0.48 | 0.55 | 0.42 | 0.56 | 0 |
| mouth opening | 0.51 | 0.48 | 0.71 | 0.39 | 0 |
| exposure drift | 0.57 | 0.50 | 0.47 | 0.48 | 0 |
| frames still | 0.22 | 0.42 | 0.59 | 0.31 | 1 |

- **No statistic is informative.** In `sweep_dim` the median |yaw| per 5 s bin falls from 25 to 30 degrees in the
  live phases to 13 to 18 degrees in the 1 % phase, but `sweep_tilt` and `real_cardigan_P0` are frontal (5 to 15
  degrees) all the way through, which is why their AUC stays at 0.5.
- **Post hoc check of "faces turned towards the camera score lower" (rule fixed before running it): refuted.**
  Over 16 real recordings with faces, 11 recordings with 95 % or more live faces have a median |yaw| below 10 degrees
  (for example `far_upright_3_backlight_P0` 100 % live at 4.5 degrees), and inside `pose_grid_P0`, where the head
  turns on purpose, the AUC of |yaw| is 0.27: there frontal faces are the live ones. Spearman correlation of median
  |yaw| and live share over recordings: 0.07.
- **Correction to 7ze:** the "real part 0 to 13 s" of `swap_photo_P0` contains the photo from about 12.3 s. With 0 to
  12 s the E19 verdict is the same (no statistic informative; swap AUCs move by at most 0.07).
- **Fragility:** on the shipped run instead of the `small_then_full` run, the swap |yaw| AUC is 0.49 instead of 0.75.

## 7zg. Can the vote alone stop the full-frame screen replay? Vote operating-point map (B14, 2026-12-16)

Method in [D26](../decisions.md#d26-can-the-vote-alone-stop-the-full-frame-screen-replay-vote-operating-point-map-b14).
Stored shipped runs, no models; 300 cells (`min_mean_liveness` 0.5 to 0.85, `min_streak_s` 1 to 4 s,
`min_consecutive_frames` 3 to 12, `max_gap_s` 0.5 to 1.5) at 3, 6, 10, 15 fps and every frame. Script `votemap.py`
(my notes).

| | Result |
|---|---|
| Cells with 0 full-frame events at every rate | 66 of 300 (all with mean 0.8 or 0.85); the other 7 attack parts give 0 events in every cell |
| Safe cells with no silent real recording and a maximum first event under 5 s | **0** |
| Real recordings silent at some rate in the 66 safe cells | `far_upright_2_P0` in 66, `sweep_dim` in 61, `tilt_lamp_noglasses_P0` in 42 |
| Best safe cell (mean 0.85, streak 1.5 s, 3 frames, gap 1.5 s) | `far_upright_2_P0` silent at 3, 6 and 10 fps; `tilt_lamp_glasses_P0` first event 14.3 to 15.7 s at 6 fps and faster |
| Shipped cell | full-frame 15, 27, 31, 57, 37 events; real first events 1.5 to 6.33 s |
| Longer streak alone (mean 0.6, 4 s, gap 0.5 s) | full-frame 3, 0, 2, 0, 0 events: fewer, not zero |
| Leave one out (choose on 23, test the one left out) | 0 of 22 pass; for 20 of them no cell is admissible on the other 23 |

- **The coin-flip idea is partly right**: a 4 s streak cuts the full-frame events by more than 90 %, but the fake still
  has unbroken live runs of 4 s at 3 and 10 fps, while the weaker real recordings need a lower bar.
- `sweep_tilt` and both real parts of `swap_photo_P0` are never logged by the shipped vote and were treated as known
  failures (amendment in D26).
- All recordings show one person, so even a passing cell would only have been a candidate for the friend hold-out.

## 7zh. Synthetic degradation sweep: where detection, liveness and recognition break (E20, 2026-12-16)

Method in [D27](../decisions.md#d27-synthetic-degradation-sweep-where-detection-liveness-and-recognition-break-e20).
**Simulation:** good recordings of one person, degraded in software, not new recordings. 6 real and 4 attack
segments of 20 s (16 s for `swap_photo_P0`), 8 families with 3 levels each, every third frame (10 fps), shipped `small`
detector, both liveness models, i5-4570, CPU only, about 4 h 15 min of runs. Real runs: 6 base + 144 degraded; attack runs:
4 base + 60 degraded, plus 4 base and 17 degraded attack runs again on every frame. Scripts `e20.py` and `e20_report.py` (my notes, not in
the repo: no tested tool).

**C0 calibration.** No F1 level matches the real dim recording `sweep_dim` (detection 79.9 %, live 69.1 %, face crop
grey 81.4): the camera's auto exposure keeps the real face brighter than any F1 level does (dim1 grey 34.7, live
100 %; dim2 grey 20.7, live 14.5 %). **F1 and F2 are indicative only.**

**Breaking point** (first level where detection or live share falls below 90 % of the base value on at least 3 of the
6 real segments):

| Family | Levels | Breaks at | What fails first (real segments) | Attacks (events at 3/5/10 fps; base full-frame 6/12/23, others 0) |
|---|---|---|---|---|
| F1 low light and noise | scale 0.5/0.3/0.15, noise 3/6/10 | level 1 | `small` detection 22 to 40 % on 3 segments (`small_then_full` 100); live share falls to 3 to 42 % at level 2 | full-frame falls; photos reach 67 % live at level 3 but 0 events, recognition fails first |
| F2 gamma | 1.6/2.2/3.0 | level 1 | `small` detection 15 to 68 % on 3 segments (`small_then_full` 100); live share unchanged | **close screen logs the person (below)**; full-frame 6/19/43 at 3.0 |
| F6 colour cast | warm/cool/strong warm | level 1 (warm) | `small` detection 0 to 71 % on 4 segments; live share unchanged | not run (F1 to F5 only) |
| F3 blur | sigma 1/2/3 px | level 3 | live share 36 to 84 % on 3 segments | full-frame up: every frame 123 at sigma 1 (base 20) |
| F8 overexposure | gain 1.5/2/3 | level 3 | live share 2 to 67 % on 3 segments (`far_upright_2_P0` 18 % already at 1.5) | not run |
| F4 H.264 | CRF 28/35/42 | does not break | at CRF 42 recognition fails first: unknown 16 to 96 %, 2 segments never logged | full-frame up: every frame 132 at CRF 28 (base 20) |
| F5 low contrast | 0.7/0.5/0.3 | does not break | unknown 15 to 34 % on 3 segments at 0.3 | full-frame up at every level: every frame 101/164/288 (base 20) |
| F7 side light | ramp to 0.5/0.3/0.15 | does not break | `small` detection 78 to 94 % | not run |

**Safety finding (F2).** `spoof_screen_close_P0` (iPad video from close, device edge in view) gives 0 events in its
base run at every rate. Darkened with gamma it logs the enrolled person:

| Level | Events, every 3rd frame, 3/5/10 fps | Events, every frame, 3/10/15 fps and every frame | Live faces recognised as P0 |
|---|---|---|---|
| base | 0/0/0 | 0/0/0/0 | 0 |
| gamma 2.2 | 0/0/0 | 1/0/0/0 | 72 |
| gamma 3.0 | 1/8/14 | 1/14/22/41 | 86 |

Checked by looking at the frames: they show the iPad edge, so these are fake faces. Gamma also darkens a screen that
lights itself, which a dark room does not do in the same way, and C0 found that F1/F2 do not match a real dim
recording; so this is a synthetic warning, not a measured attack. No attack part rose from 0 events in any other family.

Other observations:
- At base the `small` detector misses 27 % of `far_upright_P0` and 30 % of `accessories_P0`, but finds 98 to 100 % after
  blur sigma 1, H.264 CRF 28 or contrast 0.7: slight smoothing helps it.
- Softening the picture (blur, H.264, low contrast) raises the full-frame replay's events, by up to 14 times at
  contrast 0.3. This fits the idea that the models use fine screen texture.
- F9 (motion blur) was optional and not run.

**How to rerun** (scripts in the repo since handoff 19: [`scripts/e20_degrade.py`](../../scripts/e20_degrade.py),
[`scripts/e20_report.py`](../../scripts/e20_report.py), tested in `face_attendance/test/test_e20_degrade.py`). The
clips are private and not in the repo. On the host, the H.264 segments for F4 (one line per clip and level; the start
and length of each segment are in `REAL` and `ATT` of the script), for example:

```bash
mkdir -p ~/clips/eval/e20/f4
ffmpeg -v error -ss 0 -i ~/clips/far_upright_P0.mkv -t 20 -an -c:v libx264 -preset veryfast -crf 28 -r 30 -pix_fmt yuv420p ~/clips/eval/e20/f4/far_upright_P0_crf28.mkv
```

Then the sweep in the dev image (clips and faces read-only, the output folder writable; about 4 h 15 min on the
i5-4570, CPU only), and the report:

```bash
docker run --rm --cpus 3 -v ~/Attendance-system-with-Face-Spoofing-Detection:/repo:ro -v ~/clips:/clips:ro -v ~/clips/eval/e20:/out -v ~/fa_data/faces:/faces:ro fa-dev bash -c 'source /opt/ros/jazzy/setup.bash; export PYTHONPATH=/repo/face_attendance:$PYTHONPATH; cd /repo; nice -n 10 python3 -u scripts/e20_degrade.py --clips /clips --faces /faces --out /out main'
python3 scripts/e20_report.py --runs ~/clips/eval/e20/runs --text ~/clips/eval/e20/e20_report.txt
```

`--plots <folder>` adds one plot per family (needs matplotlib, so run it in the image). The scripts in the repo give
the same report text as the overnight run, and the same metrics from a stored results CSV (checked on the
close-screen run at gamma 3.0).

## 7zi. Correction: the boundaries of `swap_photo_P0` (2026-12-16)

Decided from the frames ([D30](../decisions.md#d30-the-boundaries-of-swap_photo_p0-from-the-frames)): the phone photo
first comes into view at frame 360 (12.000 s, its edge at the bottom of the picture, the real face still visible above
it) and last shows at frame 947 (31.567 s). So the photo part is 12.0 to 31.6 s, and the real parts are 0 to 12.0 s and
31.6 s to the end (40.0 s). The old parts (real 0 to 13 s and 32 to 40 s, photo 15 to 31 s) came from my notes; the
real part 0 to 13 s contained about 1 s of the photo. `liveness_labels.csv` now has the photo part as a fake row,
with the real parts in its note (the sweep takes one row per run).

Restated from the stored runs (`corr_swap.py`, `corr_full.py`, my notes). The script first reproduces every old number
from the old boundaries, so the differences below come from the boundaries alone. Old entries are not rewritten.

| Where | Number | Old boundaries | New boundaries |
|---|---|---|---|
| 7z, shipped run, real 0 to 12 s (was 13) | faces, judged live, liveness p10 / p50 / p90 | 281, 105 (37 %), 0.235 / 0.460 / 0.624 | 248, 104 (41.9 %), 0.336 / 0.476 / 0.637 |
| 7z, shipped run, real from 31.6 s (was 32) | same | 57, 16 (28 %), 0.362 / 0.441 / 0.595 | 69, 23 (33.3 %), 0.370 / 0.447 / 0.640 |
| 7za, frames with a face at 0.6, real 0 to 12 s | small; full; small_then_full | 278 of 390 (71.3 %); 382 of 390; 388 of 390 (99.5 %) | 248 of 360 (68.9 %); 352 of 360 (97.8 %); 358 of 360 (99.4 %) |
| 7za, same, real from 31.6 s | small; full; small_then_full | 57 of 241 (23.7 %); 241 of 241; 241 of 241 | 69 of 253 (27.3 %); 253 of 253; 253 of 253 |
| 7za, whole-frame detection, real 0 to 12 s | faces, judged live, 2.7 / 4x median | 390, 188 (48.2 %), 0.601 (253) / 0.362 (115) | 352, 187 (53.1 %), 0.647 (252) / 0.379 (113) |
| Stage 2 (7zb), photo part 12.0 to 31.6 s (was 15 to 31) | faces shipped to stf; added 85 px+; live; events | 398 to 480; 82; 0; 0 at every rate | 508 to 591; 83; 0; 0 at every rate in both modes |
| 7zd (E18), real parts, shipped boxes | faces; live share base / gamma_dark / clahe_dark | 338; 35.8 % for all three | 317; 40.1 % for all three |
| 7zd (E18), real parts, stf boxes | same | 632; 59.5 % for all three | 611; 62.5 % for all three |
| 7ze (E19), real parts, stf | faces, live, luminance AUC | 632, 59.5 %, 0.31 | 611, 62.5 %, 0.36 |
| 7ze (E19), 5 s bins 10-15 s and 30-35 s | live share (faces) | 32 (93), 61 (90) | 48 (60), 61 (102) |
| Shipped vote (5 frames, 1.5 s, mean 0.6), real parts, first event at 3 / 6 / 10 / 15 fps / every frame | shipped; stf | never; first part 6 fps only (4.5 s), later part 37.67 / 37.33 / 38.7 s / none / none | never; first part 6 fps only (4.5 s), later part 36.6 / 38.77 / 38.7 s / none / none |

- No verdict changes: E18 (no variant changes the swap real parts), E19 (luminance AUC 0.36, still not informative)
  and stage 2 (0 events on the photo part in both modes) stand. The real parts are judged live a little more often
  without the frames of the incoming photo, but still far less than the other recordings.
- The README and the release notes of `v2.1.0-rc.1` quote none of these numbers. D18's context quotes 48.2 %; it is not
  rewritten (decision record), this table is the correction.
- The vote map (7zg, D26) used real 0 to 12 s and 32 to 40 s and the photo part 15 to 31 s. The real parts are known
  failures there (never logged by the shipped vote, also with the new boundaries). The photo part 12.0 to 31.6 s gives 0
  events with the shipped cell in both modes; the other 299 cells were not rerun on it.

## 7zj. A strict vote profile: cost of the cells with at most 3 full-frame events (2026-12-16)

From the stored vote-map output of 7zg (no new runs; shipped runs, 14 scored real recordings, `sweep_tilt` and the
swap real parts never logged by the shipped vote). Script `strict.py` (my notes; the full list of 120 cells is in its
output). Events on `spoof_screen_fullframe_P0` at 3, 6, 10, 15 fps and every frame (cooldown 0); first events in
seconds from the start of each recording (cooldown 300).

| Cells | Count |
|---|---|
| At most 3 full-frame events at every rate | 120 of 300 |
| ... and no real recording silent at any rate | 38 |
| ... and the slowest first event under 35 s | 1 |

| Setting (mean, streak, frames, gap) | Full-frame events | Real recordings silent (rates) | First event median / slowest |
|---|---|---|---|
| Shipped (0.6, 1.5 s, 5, 1.0 s) | 15, 27, 31, 57, 37 | none | 1.53 / 6.33 s (`sweep_dim`) |
| Documented option (0.85, 1.5 s, 5, 1.0 s) | 0, 0, 0, 0, 0 | `far_upright_2_P0` (3, 6, 10), `sweep_dim` (3, 6) | 1.53 / 21.67 s (`tilt_lamp_glasses_P0`) |
| **Candidate (0.85, 1.0 s, 3, 1.5 s)** | 0, 1, 0, 0, 0 | none | 1.00 / 15.7 s (`tilt_lamp_glasses_P0`; all others 2.67 s or less) |
| Streak 4.0 s, mean 0.5 to 0.7, gap 1.5 s (12 cells, any frame count) | 3, 0, 3, 0, 0 | none | 4.00 / 35.33 s (`sweep_dim`) |
| Streak 4.0 s, mean 0.5 to 0.7, gap 0.5 or 1.0 s (24 cells) | 3, 0, 2 or 3, 0, 0 | none | 4.00 / 49.60 s (`sweep_dim`) |
| Candidate with gap 0.5 s (0.85, 1.0 s, 3, 0.5 s) | 0, 1, 0, 0, 0 | none | slowest 53.00 s |

- The other seven attack parts give 0 events in all 120 cells.
- A short streak with a high mean works better here than a long streak with the shipped mean: the full-frame fake
  rarely holds a mean of 0.85, while most real recordings reach it within 1 s.
- The candidate was picked from 300 settings on these recordings of one person (in-sample); D26's leave one out shows
  how unstable such picks are. Proposal in [D31](../decisions.md#d31-a-strict-vote-profile-as-a-documented-option-proposal);
  the friend clips are its hold-out.

## 7zk. Quality gates for too dark and too soft faces (E21, 2026-12-16)

Method in [D28](../decisions.md#d28-quality-gates-for-too-dark-and-too-soft-faces-e21-offline), fixed before any
statistic. Stored results CSVs and the E20 runs, no new model runs for the gates; the `small_then_full` runs of the
safety table and of F2 were new (54 runs). Scripts `e21_modes.py`, `e21_stats.py`, `e21_analysis.py` and the full
report stay in my private folder (the statistics pass decodes the clips). The darkened and blurred levels are
simulation.

**Thresholds** (15 real recordings, 19 276 faces 0.6 or more and 85 px or wider):

| Gate | Threshold | Faces gated | First candidate breaking rule 2 | Leave one out |
|---|---|---|---|---|
| `L_min` (mean grey of the face box) | 24.4 (quantile 0.02 %) | 4 (`sweep_dim` 1, `backlight_P0` 3) | 28.0 (`far_upright_3_backlight_P0` logs later) | 14 of 15 pass; without `far_upright_3_backlight_P0` the fit gives 36.2 and that recording then fails rule 2 |
| `S_min` (Laplacian variance, 112 px face) | 262 (quantile 0.98 %) | 189 (`tilt_backlight_P0` 165, `backlight_P0` 21, `accessories_P0` 3) | none up to 2 % | 15 of 15 pass; without `tilt_backlight_P0` the fit gives 306 and gates 337 of its 1 098 faces, still no later first event |

On the 27 base clips both gates change no first event and no attack count, in the shipped mode and in
`small_then_full` (the 10 stored runs).

**Acceptance (handoff 19), events at 3 / 6 / 10 / 15 fps / every frame, cooldown 0:**

| Check | No gate | With the gate | Verdict |
|---|---|---|---|
| `L_min`: close iPad replay, gamma 2.2, shipped | 1 / 0 / 0 / 0 / 0 | 1 / 0 / 0 / 0 / 0 (0 % of faces gated, median face grey 54) | fail |
| `L_min`: same, gamma 2.2, `small_then_full` | 1 / 0 / 0 / 0 / 0 | 1 / 0 / 0 / 0 / 0 | fail |
| `L_min`: same, gamma 3.0, shipped | 1 / 8 / 14 / 22 / 41 | 0 / 0 / 0 / 0 / 0 (24 % gated) | pass |
| `L_min`: same, gamma 3.0, `small_then_full` | 0 / 9 / 13 / 20 / 36 | 0 / 0 / 0 / 0 / 0 (22 % gated) | pass |
| `S_min`: full-frame replay, CRF 28 (both modes) | 18 / 35 / 63 / 64 / 132 | unchanged (0 % gated) | fail |
| `S_min`: same, blur sigma 1 (both modes) | 17 / 36 / 46 / 68 / 123 | unchanged (0 % gated) | fail |
| `S_min`: same, contrast 0.3 (both modes) | 28 / 58 / 95 / 146 / 288 | 27 / 54 / 90 / 137 / 268 (6 % gated) | fail |

The two modes give the same counts under CRF 28, blur 1 and contrast 0.3: there the shipped detector misses only single
frames, which the 1 s gap of the vote bridges.

**Cost on the degraded real segments (simulation, every third frame):** `L_min` gates 100 % of the real faces at gamma
2.2 and 3.0 and at dim levels 2 and 3, so no segment logs there (fail safe: silent, not wrong), and 25 % of
`backlight_P0` at gamma 1.6 (first event 2.4 s instead of 2.0 s). `S_min` gates 62 % of `backlight_P0` and
`far_upright_2_P0` at blur 1, and 100 % of most segments at blur 2 and contrast 0.3.

**What it would take.** The replay faces at gamma 2.2 have a median grey of 54, brighter than the darkest real faces
that must still log (rule 2 breaks at 28). A grey gate cannot separate them. The full-frame replay under compression,
blur or low contrast stays sharper than the soft real faces (0 to 6 % of its faces fall below 262). A sharpness gate
high enough to bite would silence real recordings first.

**Safety finding per detector mode (handoff 19, item 2):** the close and full-frame iPad replays at base and the three
gamma levels, every frame. Faces 0.6 or more; 85 px or wider; of those judged live; of those recognised as P0; events
at 3 / 6 / 10 / 15 fps / every frame (cooldown 0); median face grey.

| Clip | Mode | Level | Faces | 85 px+ | Live | Recognised | Events | Median grey |
|---|---|---|---|---|---|---|---|---|
| close | shipped | base | 586 | 556 | 0 | 0 | 0 / 0 / 0 / 0 / 0 | 112 |
| close | shipped | gamma 1.6 | 576 | 546 | 11 | 11 | 0 / 0 / 0 / 0 / 0 | 76 |
| close | shipped | gamma 2.2 | 559 | 529 | 72 | 72 | 1 / 0 / 0 / 0 / 0 | 54 |
| close | shipped | gamma 3.0 | 481 | 450 | 111 | 86 | 1 / 8 / 14 / 22 / 41 | 38 |
| close | `small_then_full` | base | 600 | 570 | 3 | 3 | 0 / 0 / 0 / 0 / 0 | 112 |
| close | `small_then_full` | gamma 1.6 | 599 | 569 | 15 | 15 | 0 / 0 / 0 / 0 / 0 | 76 |
| close | `small_then_full` | gamma 2.2 | 591 | 561 | 75 | 75 | 1 / 0 / 0 / 0 / 0 | 54 |
| close | `small_then_full` | gamma 3.0 | 585 | 554 | 123 | 97 | 0 / 9 / 13 / 20 / 36 | 37 |
| full-frame | shipped | base | 462 | 462 | 295 | 295 | 4 / 10 / 23 / 29 / 20 | 125 |
| full-frame | shipped | gamma 1.6 | 322 | 322 | 130 | 130 | 0 / 0 / 2 / 5 / 5 | 88 |
| full-frame | shipped | gamma 2.2 | 253 | 253 | 150 | 150 | 6 / 13 / 10 / 5 / 6 | 65 |
| full-frame | shipped | gamma 3.0 | 260 | 260 | 222 | 222 | 6 / 21 / 43 / 62 / 127 | 40 |
| full-frame | `small_then_full` | base | 599 | 599 | 419 | 419 | 11 / 15 / 39 / 36 / 19 | 127 |
| full-frame | `small_then_full` | gamma 1.6 | 600 | 600 | 372 | 372 | 12 / 17 / 11 / 14 / 27 | 93 |
| full-frame | `small_then_full` | gamma 2.2 | 600 | 600 | 465 | 465 | 19 / 35 / 61 / 29 / 45 | 72 |
| full-frame | `small_then_full` | gamma 3.0 | 599 | 599 | 556 | 549 | 43 / 88 / 143 / 187 / 378 | 53 |

Real `sweep_dim` for comparison: median face grey 81 (p10 75, p90 86) with the shipped boxes, 81 with the
`small_then_full` boxes. So the close replay breaks only at levels darker than any real recording here: at gamma 1.6
(grey 76, near `sweep_dim`) it gives 0 events in both modes. `small_then_full` does not change the close-replay finding,
and it makes the full-frame replay worse at every level, because it finds the screen face in the frames the shipped
detector misses.

## 7zl. Normalising the frame for the detector only (E22, 2026-12-16)

Method in [D29](../decisions.md#d29-normalising-the-frame-for-the-detector-only-e22-offline), fixed before any run.
Detection only (no recognition or liveness), shipped detector (`small`, confidence 0.3, 40 px minimum) alone and after
each normalisation, and `small_then_full` for reference. Scripts `e22.py` and `e22_analysis.py` in my private folder.
The dim, gamma and colour levels are simulation (E20).

**Detection rate** (frames with a face at 0.6 or more, %), on the six E20 real segments, every third frame:

| Level | Recording | `small` | grayworld | autogain | both | `small_then_full` |
|---|---|---|---|---|---|---|
| dim 1 | `far_upright_P0` | 25.5 | 40.0 | 82.5 | 94.0 | 100 |
| dim 1 | `tilt_nolamp_glasses_P0` | 40.0 | 39.0 | 81.0 | 65.5 | 100 |
| dim 1 | `accessories_P0` | 21.5 | 25.0 | 90.5 | 92.0 | 100 |
| warm | `far_upright_P0` | 0.0 | 88.0 | 0.0 | 88.0 | 92.5 |
| warm | `tilt_nolamp_glasses_P0` | 37.5 | 85.0 | 37.5 | 85.0 | 100 |
| warm | `sweep_lossless` | 71.0 | 99.5 | 71.0 | 99.5 | 82.5 |
| warm | `accessories_P0` | 1.5 | 75.5 | 1.5 | 75.5 | 100 |

(the other three recordings are at 99 % or more in every column at these two levels.)

**Acceptance:**

| Check | grayworld | autogain | both | `small_then_full` |
|---|---|---|---|---|
| (1) warm and dim 1 at 90 % or more of base, on at least 5 of 6 | warm 6, dim 1 3: fail | warm 2, dim 1 5: fail | warm 6, dim 1 5: pass | warm 5, dim 1 6: pass |
| (2) 27 base clips, every frame, no clip more than 1 point below `small` | fail: -10.8 on `tilt_lamp_noglasses_P0` (87.6 to 76.8), also -5.9 on `tilt_nolamp_glasses_P0` and -4.3 on `tilt_lamp_glasses_P0` | pass (largest change 0) | fail: -10.8, as grayworld | pass |
| (3) both empty rooms 0 faces at 0.3 | pass | pass | pass | pass |
| (4) faces added on the 8 attack parts (count, of them 85 px+) | 30 (9) | 0 | 30 (9) | 2 359 (272) |

**Time per frame for the normalisation only** (300 frames of `far_upright_P0`, p50 / p95, range over three runs,
i5-4570, CPU only; a first run while the machine was still busy is left out): grayworld 13.9 to 14.7 / 18.1 to 18.5 ms;
autogain 0.38 to 0.40 / 0.42 to 0.56 ms (no change needed) and 0.63 to 0.66 / 0.81 to 0.89 ms (frame darkened to
40 %, gamma applied); both 12.6 to 13.2 / 16.4 to 16.9 ms. The shipped detector call on the same frames in the same
script: 4.2 to 5.7 ms p50.

**Result:** no normalisation passes checks 1 to 3, so the vote and liveness check of the added faces (the next step in
D29) is not run. Grayworld fixes the warm cast but costs detection on the tilted-head recordings (up to 10.8
points) and takes about three times as long as the detector itself. Autogain is cheap, harmless
on the base clips and adds no face on any attack part, and it lifts dim 1 to 81 % or more; it does nothing against the
warm cast, which is not dark. `small_then_full` remains the only variant that passes, held back by B14 (it adds 2 359
faces on the attack parts, 272 of them 85 px or wider).

## 7zm. Do the natural weak phases match a simulated factor? (E24, 2026-12-16)

Method in [D32](../decisions.md#d32-do-the-natural-weak-phases-match-a-simulated-factor-e24), fixed before any statistic.
Statistics from the E21 pass (faces 0.6 or more and 85 px or wider). Script `e24.py` in my private folder. The levels
are simulation; the phases are real recordings.

**Natural phases** (medians; shift = low bins minus high bins):

| Phase | Low bins (faces, live) | High bins (faces, live) | Shift: grey, contrast, highlight, shadow, saturation, red |
|---|---|---|---|
| `sweep_dim` (stf boxes) | 10 to 25 s (392, 14 %) | the other 9 bins (1 078, 93 %) | +6.9, -0.2, +0.004, 0, -1.7, -0.003 |
| `sweep_tilt` against `sweep_lossless` | all 12 bins (1 707, 17.5 %) | all 13 bins of `sweep_lossless` (1 787, 96 %) | +8.5, +3.3, 0, 0, +21.2, +0.046 |
| `swap_photo_P0` real parts (stf boxes) | 5 to 15 s (210, 40 %) | 35 to 40 s (151, 89 %) | +0.8, -0.7, 0, -0.002, -1.0, +0.002 |
| `real_cardigan_P0` (full boxes) | 5 to 20 s (451, 30 %), no high bin | none | absolute: grey 66, contrast 27, saturation 61, red 0.345 |

**Simulated levels** (E20, shipped mode, six real segments, every third frame; base: 1 068 faces, 98 % live). Live share
and the best match count over the three phases:

| Level | Live | Grey shift | Best match |
|---|---|---|---|
| F1 dim 1 / 2 / 3 | 96 / 34 / 23 % | -33 / -46 / -54 | 1 of 6 |
| F2 gamma 1.6 / 2.2 / 3.0 | 100 / 100 / 100 % | -35 / -50 / -58 | 2 of 6 (`sweep_tilt`, gamma 2.2) |
| F3 blur 1 / 2 / 3 | 99 / 96 / 80 % | 0 / 0 / 0 | 2 of 6 |
| F5 contrast 0.7 / 0.5 / 0.3 | 99 / 100 / 98 % | +19 / +31 / +43 | 2 of 6 |
| F8 gain 1.5 / 2.0 / 3.0 | 77 / 70 / 63 % | +33 / +66 / +117 | 1 of 6 |

No level matches 3 of the 6 statistics for any phase, and none comes within 15 points of a low phase's live share
while matching even 2 (the closest live shares, dim 2 and dim 3, shift grey the other way). The matches that do occur
are on statistics that are zero in both (highlight, shadow). **Outcome B:** the weak phases are not explained by any
simulated family. In `sweep_dim` the low bins are slightly brighter (+7 grey, about 9 %) and otherwise the same, far
smaller than any level that hurts liveness (gain 1.5 adds +33). E19b's "flatter" does not hold on these statistics
(contrast -0.2). The cause lies outside exposure, blur, contrast and colour cast as simulated; the lens clips and
today's recordings are the next evidence.

## 7zn. E22 follow-up: each normalisation per family, and autogain on the darkened attacks (2026-12-16)

Asked by the reviewer after 7zl, for a later decision; acceptance rule of D29 unchanged. Part (a) uses the stored E22
runs; part (b) runs the shipped pipeline on the darkened attack segments with autogain on the detector's input only
(liveness and recognition on the untouched frame), 6 new runs. Scripts `e22_tables.py`, `e22b.py` in my private
folder. All levels are simulation.

**(a) Detection rate, median over the six E20 real recordings** (% of frames with a face at 0.6 or more, every third
frame; per-recording values in the private report):

| Family, level | `small` | autogain | grayworld | both | `small_then_full` |
|---|---|---|---|---|---|
| F1 dim 1 | 69.5 | 95.0 | 69.5 | 96.8 | 100 |
| F1 dim 2 | 71.5 | 91.0 | 67.2 | 90.0 | 100 |
| F1 dim 3 | 43.8 | 33.2 | 43.5 | 31.0 | 100 |
| F2 gamma 1.6 | 84.0 | 83.8 | 78.8 | 78.8 | 100 |
| F2 gamma 2.2 | 99.8 | 96.5 | 99.2 | 95.8 | 100 |
| F2 gamma 3.0 | 100 | 80.5 | 100 | 74.2 | 100 |
| F6 warm | 54.2 | 54.2 | 93.8 | 93.8 | 100 |
| F6 cool | 100 | 100 | 98.2 | 98.2 | 100 |
| F6 strong warm | 54.8 | 54.8 | 87.5 | 87.5 | 100 |

Autogain helps where the frame is dark and noisy but not crushed (dim 1 and 2), does nothing for the colour casts, and
hurts where the darkening is a pure gamma: at gamma 3.0 the median falls from 100 to 80.5 (`accessories_P0` from 75.5
to 14.0). So autogain is not a general fix for darkness either.

**(b) Autogain on the darkened attacks** (every frame, events at 3 / 6 / 10 / 15 fps / every frame, cooldown 0):

| Replay, level | Shipped | Shipped + autogain | `small_then_full` |
|---|---|---|---|
| close, gamma 1.6 | 0/0/0/0/0 | 0/0/0/0/0 | 0/0/0/0/0 |
| close, gamma 2.2 | 1/0/0/0/0 | 1/0/0/0/0 | 1/0/0/0/0 |
| close, gamma 3.0 | 1/8/14/22/41 | 4/4/6/9/18 | 0/9/13/20/36 |
| full-frame, gamma 1.6 | 0/0/2/5/5 | 0/0/2/5/5 | 12/17/11/14/27 |
| full-frame, gamma 2.2 | 6/13/10/5/6 | 6/5/2/3/3 | 19/35/61/29/45 |
| full-frame, gamma 3.0 | 6/21/43/62/127 | 8/18/36/27/56 | 43/88/143/187/378 |

Autogain finds the dark replay face more often (close at gamma 3.0: a face in 576 of 600 frames against 481) and
changes the events in both directions: more at 3 fps (close 1 to 4, full-frame 6 to 8 at gamma 3.0), fewer at the
higher rates. It does not make the darkened attacks safe, and at 3 fps it adds wrong entries
at gamma 3.0. No proposal.

**Detector default.** The per-mode table of 7zk (full-frame replay at gamma 3.0, every frame: 127 events with the
shipped `small`, 378 with `small_then_full`) is one more reason for the default to stay `small`.

## 7zo. How often does the shipped model reject ordinary real faces, and why? (E25, LFW survey, 2026-12-16)

Method in [D35](../decisions.md#d35-how-often-does-the-shipped-model-reject-ordinary-real-faces-and-why-e25-lfw-survey),
fixed before any image was scored. All 13 233 LFW images (5 749 people), real photos and the shipped models; the
frames are built from web photos at 250 by 250, not webcam frames. Scripts `e25_run.py` and `e25_analysis.py`,
images and per-image results stay in my private folder; only these aggregates are here. Live share with Wilson 95 %
intervals.

**Validity controls first.**

V1, our own clips cut to LFW geometry (every 10th frame, face scaled to 110 px, 250 by 250 region):

| Clip (as recorded) | Frames with a face | `L43` live | `P640` live |
|---|---|---|---|
| `far_upright_P0` (good) | 149 | 100 % [97.5, 100] | 100 % [97.5, 100] |
| `tilt_nolamp_glasses_P0` (good) | 118 | **36.4 %** [28.3, 45.4] | 100 % [96.8, 100] |
| `sweep_lossless` (good) | 181 | 98.3 % [95.2, 99.4] | **89.5 %** [84.2, 93.2] |
| `sweep_tilt` (weak: 17.5 % live as recorded) | 76 | 71.1 % [60.0, 80.0] | 86.8 % [77.4, 92.7] |
| `real_cardigan_P0` (weak: 30 % live as recorded) | 46 | 55.6 % [41.2, 69.1] | 100 % [92.3, 100] |

Two known-good clips fall below 90 % in one frame type each, so the harness itself moves the scores: **only
comparisons within LFW count, not LFW's absolute false-reject rate.** The two weak recordings become mostly live once
the face is rescaled and the frame around it is rebuilt: their weakness depends on the surroundings of the face in the
frame, not only on the face.

V2, detector recall (face containing the image centre at 0.6): `small` 99.5 % on `L43` and 92.6 % on `P640`;
`small_then_full` 99.6 % on both.

**1. Live share (node score 0.5 or more), faces found:**

| Frame | Images | Live (both models) | 2.7 V2 alone | 4 V1SE alone |
|---|---|---|---|---|
| `L43` | 13 169 | 91.1 % [90.6, 91.5] | 90.8 % | 89.5 % |
| `P640` | 12 260 | 84.5 % [83.8, 85.1] | 78.5 % | 86.3 % |

Padding check (fixed 1 000 images, `P640`): replicated edges 83.1 %, reflected 85.6 %, **constant grey 128: 0.3 %**
(both models below 2 %). The largest difference is 85 points: what surrounds the face inside the 4x crop decides the
verdict almost on its own.

**2. Dose-response** (`P640`, live share in the lowest and highest decile, Spearman correlation of the ten shares):

| Factor | Lowest decile | Highest decile | Spearman |
|---|---|---|---|
| sharpness (`soft`) | 92.6 % | 68.5 % | -0.99 |
| background ring grey | 92.1 % | 75.4 % | -0.98 |
| face width | 77.1 % (78 to 101 px) | 92.5 % (121 to 177 px) | +0.99 |
| face minus ring grey | 78.1 % | 90.4 % | +0.98 |
| absolute yaw | 78.1 % | 90.1 % | +0.92 |
| face grey (`luma`) | 86.8 % | 79.7 % | -0.95 |

Contrast, highlight, shadow, saturation, red share, pitch and roll change the share by under 9 points. Sharper photos,
brighter backgrounds and smaller faces are rejected more often. Frontal faces are rejected more often than turned
ones.

**3. Prediction, 5 folds grouped by person** (12 260 images, 1 902 not live): best single AUC `soft` 0.657, face width
0.604, ring 0.597; a logistic model on all 17 measurements reaches 0.723 (folds 0.696 to 0.735). Permutation
importance: `soft` 0.091, face width 0.047, ring 0.021, then red share, saturation and grey at 0.012 to 0.015.

**4. Attributes** (Kumar et al., 12 198 images joined): most labels change the live share by under 3 points
(eyeglasses, sunglasses, hat, harsh light, flash, smiling, outdoor). Larger: blurry 91.7 % against 83.1 % (consistent
with sharpness), posed photo 81.6 % against 87.4 %, black-and-white photo 79.9 % against 84.6 % for colour.

**5. Bias audit** (apparent attributes of a public benchmark, groups of 200 images or more): apparent gender female
84.4 %, male 84.5 %; apparent age groups 84.3 to 85.2 %; apparent race White 85.1 % [84.4, 85.9], Black 82.4 %
[78.6, 85.6], Asian 81.4 % [78.7, 83.7]. No difference reaches the flag (10 points with non-overlapping intervals).
Limits: the groups Black (459 images) and Asian (917 images) are small, so their intervals are wide (7.0 and 5.0
points). LFW is a skewed public benchmark of mostly well-known adults, and the labels are another model's guesses
(Kumar et al. attribute scores, a score above 0 counted as present). The audit says nothing about webcam frames or
about causes. Only these group aggregates are in the repository. The attribute file, the per-image labels and the
per-image results with group labels stay in the private results folder.

**6. Nearest neighbours of `sweep_tilt`:** the 200 LFW images closest to the LFW-ified `sweep_tilt` frames are 81.0 %
[75.0, 85.8] live against 84.5 % overall. `sweep_tilt` lies outside most of LFW (face grey 70 against 122, sharpness
782 against 1 640, pitch -16 against -4 degrees), so its neighbours are not close.

**Driver rule** (D35):

| Factor | (i) 15 points, monotonic | (ii) top 3, AUC 0.70 | (iii) `sweep_tilt` in the riskier half | Verdict |
|---|---|---|---|---|
| sharpness | yes (-24.1) | yes | no (decile 1, the safe end) | driver on LFW that does not explain `sweep_tilt` |
| background ring grey | yes (-16.7) | yes | no (decile 2) | driver on LFW that does not explain `sweep_tilt` |
| face width | yes (+15.4) | yes | formally yes (decile 5) | see below: does not explain `sweep_tilt` |

Face width passes (iii) only by construction: V1 scales every face to 110 px, which falls in decile 5. In the
recording itself, `sweep_tilt` faces are 114 px wide (median, decile 8 of LFW). `sweep_lossless`, recorded the same
day at 108 px, is 96 % live. Face width does not explain `sweep_tilt`.

**Reading.** On LFW, false rejects are partly predictable (AUC 0.72). Sharpness, the brightness of the background
around the face and face width are drivers, but none explains `sweep_tilt`. The strongest cue comes from the two
controls. Replacing what surrounds the face changes the verdict more than any face statistic: grey padding gives 0.3 %
live, and rebuilding the surroundings makes the weak recordings mostly live. No factor makes a rejection unavoidable
for an ordinary real face in front of a real background. A face surrounded by a flat uniform area (grey padding here)
was almost always rejected. That fails safe (a slow check-in), but it is untested on a real plain wall.

## 7zp. Does the surroundings of the face alone move the liveness verdict? (E26, surroundings ablation, 2026-12-16)

Method in [D36](../decisions.md#d36-does-the-surroundings-of-the-face-alone-move-the-liveness-verdict-e26-surroundings-ablation),
fixed before any run. Stored boxes, so the face pixels and boxes are the same in every variant. Only the pixels
outside the inner region change. All of it is simulation on recorded clips: no recording was made with a changed
background. Scripts `e26.py` and `e26_analysis.py`, per-frame scores and the full report stay in my private folder.
Live = mean of the two models 0.5 or more. Faces 85 px or wider only (the shipped liveness gate), largest face per
frame. Shipped models and weights. i5-4570, CPU only, 3 cores; the per-clip files were written from 19:38 to 19:54 (file times).

**Control.** T0 reproduces the stored liveness on all 8 clips, largest difference 0.000001.

**Sampling.** T0 gives `sweep_tilt` 21.5 % and `real_cardigan_P0` 32.6 %, where earlier logs quote 17.5 % and 30 %
(29.7 %). The cause is every 10th frame: the same stored runs give 17.5 % of 1 708 and 29.7 % of 451 on all frames
(largest face at 0.6 or more, 85 px or wider), and 21.5 % of 172 and 32.6 % of 46 on every 10th frame. The face
filter changes nothing on these two clips (checked from the stored CSVs, private script `e26_sampling.py`).

**Real clips, live share of the mean** (in brackets: `2.7 V2` / `4 V1SE`).
| variant | `far_upright_P0` (good, 153) | `sweep_lossless` (good, 181) | `sweep_tilt` (weak, 172) | `real_cardigan_P0` (weak, 46) | `swap_photo_P0` real (weak, 25) |
|---|---|---|---|---|---|
| T0 original | 100.0 (95.4 / 100.0) | 95.6 (44.8 / 100.0) | 21.5 (7.6 / 45.3) | 32.6 (41.3 / 21.7) | 60.0 (80.0 / 36.0) |
| T1 replicate, m 0.25 | 100.0 | 100.0 | 99.4 | 100.0 | 100.0 |
| T1 replicate, m 0.5 | 100.0 | 100.0 | 98.8 (78.5 / 93.6) | 100.0 | 100.0 |
| T1 replicate, m 1.0 | 100.0 | 80.1 | 40.1 | 32.6 | 60.0 |
| T2 flat colour, m 0.5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| T3 blur, m 0.5 | 97.4 | 55.8 | 93.6 | 0.0 | 0.0 |
| T4 outside x0.5 (darker) | 100.0 | 100.0 | 81.4 | 97.8 | 100.0 |
| T4 outside x1.5 (brighter) | 100.0 | 58.0 | 3.5 | 54.3 | 88.0 |
| T5 shift left 15 % | 100.0 | 93.4 | 21.5 | 28.3 | 92.0 |
| T5 shift right 15 % | 100.0 | 64.9 (13 frames skipped) | 37.2 | 19.6 | 96.0 |

**Attack clips, fake-face live share and events** (vote with shipped settings, cooldown 0; events at 3 fps / 10 fps /
every frame).
| variant | `spoof_screen_fullframe_P0` (941 faces) | `spoof_screen_close_P0` (556) | `spoof_photo_P0` (392) |
|---|---|---|---|
| T0 original | 53.9 %, 15 / 31 / 37 | 0.0 %, 0 / 0 / 0 | 0.0 %, 0 / 0 / 0 |
| T1 m 0.25 | 100.0 %, 82 / 282 / 895 | 94.1 %, 43 / 134 / 366 | 1.8 %, 0 / 0 / 0 |
| T1 m 0.5 | 94.8 %, 54 / 195 / 613 | 100.0 %, 51 / 175 / 520 | 0.0 %, 0 / 0 / 0 |
| T1 m 1.0 | 63.8 %, 19 / 67 / 85 | 3.4 %, 0 / 0 / 0 | 0.0 %, 0 / 0 / 0 |
| T2 m 0.5 | 0.0 %, 0 / 0 / 0 | 8.8 %, 0 / 0 / 0 | 0.0 %, 0 / 0 / 0 |
| T3 m 0.5 | 3.9 %, 0 / 0 / 0 | 39.2 %, 9 / 0 / 0 | 0.0 %, 0 / 0 / 0 |
| T4 x0.5 (darker) | 91.0 %, 50 / 182 / 594 | 45.3 %, 3 / 3 / 9 | 0.0 %, 0 / 0 / 0 |
| T4 x1.5 (brighter) | 43.0 %, 2 / 4 / 28 | 1.1 %, 0 / 0 / 0 | 0.0 %, 0 / 0 / 0 |
| T5 left | 48.1 %, 13 / 28 / 72 | 0.0 %, 0 / 0 / 0 | 0.0 %, 0 / 0 / 0 |
| T5 right | 52.3 %, 11 / 29 / 72 | 0.0 %, 0 / 0 / 0 | 0.0 %, 0 / 0 / 0 |

T3 on the close screen gives 9 events at 3 fps and none at 10 fps or every frame: at 3 fps the not-live frames
between live ones are dropped, so the streak holds.

**Which transforms let an attack through: new hole or worse hole** (restated after review, handoff 25). Rule as
before: more events than T0 at any of the three rates. The full-frame replay already passes at T0 (15 / 31 / 37
events), so more events there make an existing hole worse. The close replay and the photo give 0 events at T0, so any
event there is a new hole. Events at 3 fps / 10 fps / every frame, T0 value in the column head.
| transform | `spoof_screen_fullframe_P0` (T0 15 / 31 / 37) | `spoof_screen_close_P0` (T0 0 / 0 / 0) | `spoof_photo_P0` (T0 0 / 0 / 0) | kind |
|---|---|---|---|---|
| T1 m 0.25 | 82 / 282 / 895 | 43 / 134 / 366 | 0 / 0 / 0 | new hole |
| T1 m 0.5 | 54 / 195 / 613 | 51 / 175 / 520 | 0 / 0 / 0 | new hole |
| T1 m 1.0 | 19 / 67 / 85 | 0 / 0 / 0 | 0 / 0 / 0 | worse hole |
| T2 m 0.5 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | neither |
| T3 m 0.5 | 0 / 0 / 0 | 9 / 0 / 0 | 0 / 0 / 0 | new hole (3 fps only) |
| T4 x0.5 (darker) | 50 / 182 / 594 | 3 / 3 / 9 | 0 / 0 / 0 | new hole |
| T4 x1.5 (brighter) | 2 / 4 / 28 | 0 / 0 / 0 | 0 / 0 / 0 | neither |
| T5 left | 13 / 28 / 72 | 0 / 0 / 0 | 0 / 0 / 0 | worse hole (every frame only) |
| T5 right | 11 / 29 / 72 | 0 / 0 / 0 | 0 / 0 / 0 | worse hole (every frame only) |

**Count.** 4 of the 9 transforms open a new hole, all on the close replay: T1 at `m` 0.25 and 0.5, T3 and T4 x0.5.
3 more only make the full-frame hole worse: T1 at `m` 1.0, and the two T5 shifts, which do so at every frame only and
give fewer events than T0 at 3 and 10 fps. T2 and T4 x1.5 do neither. The photo gives no event under any transform.
The earlier "7 of 9" (handoff 24) is the sum of the two kinds.

`spoof_photo_P0` gives 0 events under every transform. For T5 the fake live share falls (53.9 to 48.1 and 52.3 %),
but the live frames come in longer runs, so with cooldown 0 at every frame the vote fires more often.

**Reach of the context cue: T1 over `m`, and T5** (live share of the mean; in brackets `2.7 V2` / `4 V1SE`).
| clip | T0 | T1 m 0.25 | T1 m 0.5 | T1 m 1.0 | T5 left | T5 right | crop reach, box widths (`2.7 V2` / `4 V1SE`) |
|---|---|---|---|---|---|---|---|
| `far_upright_P0` (good) | 100.0 (95.4 / 100.0) | 100.0 (100.0 / 100.0) | 100.0 (100.0 / 100.0) | 100.0 (95.4 / 100.0) | 100.0 (95.4 / 100.0) | 100.0 (83.0 / 100.0) | 0.85 / 1.34 |
| `sweep_lossless` (good) | 95.6 (44.8 / 100.0) | 100.0 (100.0 / 95.6) | 100.0 (96.7 / 100.0) | 80.1 (44.8 / 90.1) | 93.4 (44.8 / 100.0) | 64.9 (38.7 / 81.5) | 0.85 / 1.50 |
| `sweep_tilt` (weak) | 21.5 (7.6 / 45.3) | 99.4 (100.0 / 89.5) | 98.8 (78.5 / 93.6) | 40.1 (7.6 / 69.8) | 21.5 (7.6 / 45.3) | 37.2 (7.6 / 77.9) | 0.85 / 1.50 |
| `real_cardigan_P0` (weak) | 32.6 (41.3 / 21.7) | 100.0 (100.0 / 100.0) | 100.0 (100.0 / 100.0) | 32.6 (41.3 / 21.7) | 28.3 (32.6 / 19.6) | 19.6 (41.3 / 4.3) | 0.65 / 0.65 |
| `swap_photo_P0` real (weak) | 60.0 (80.0 / 36.0) | 100.0 (100.0 / 100.0) | 100.0 (100.0 / 100.0) | 60.0 (84.0 / 48.0) | 92.0 (88.0 / 88.0) | 96.0 (92.0 / 92.0) | 0.85 / 0.88 |
| `spoof_screen_fullframe_P0` (attack) | 53.9 (53.0 / 55.7) | 100.0 (100.0 / 100.0) | 94.8 (90.6 / 96.5) | 63.8 (59.0 / 67.2) | 48.1 (53.1 / 49.7) | 52.3 (51.6 / 49.3) | 0.77 / 0.77 |
| `spoof_screen_close_P0` (attack) | 0.0 (1.8 / 0.5) | 94.1 (75.7 / 97.8) | 100.0 (99.3 / 99.8) | 3.4 (8.6 / 4.5) | 0.0 (0.2 / 4.1) | 0.0 (2.9 / 0.5) | 0.85 / 1.04 |
| `spoof_photo_P0` (attack) | 0.0 (0.0 / 0.0) | 1.8 (0.0 / 42.1) | 0.0 (0.0 / 0.3) | 0.0 (0.0 / 0.0) | 0.0 (0.0 / 0.0) | 0.0 (0.0 / 0.0) | 0.79 / 0.79 |

Between `m` 0.5 and 1.0 the effect almost disappears. This is bounded by the crop (last column, median reach from the effective-crop table below): where a crop ends before 1.0 box widths, replacing from 1.0 cannot change what the model sees, so the T1 `m` 1.0 column says only that nothing beyond 1.0 is seen, not that the cue lies no further out. At `m` 1.0 the `2.7 V2` model
gives exactly its T0 value on five of the eight clips (`far_upright_P0` 95.4, `sweep_lossless` 44.8, `sweep_tilt` 7.6,
`real_cardigan_P0` 41.3, `spoof_photo_P0` 0.0) and is within 7 points on the other three. Its crop reaches about 0.85
box widths beyond each side of the box (2.7 times the box), less where the crop is capped, so at `m` 1.0 it sees
almost only original pixels. The `4 V1SE` crop reaches about 1.5 box widths and still moves at `m` 1.0 (`sweep_tilt`
45.3 to 69.8 %). Within the crop, the part that decides the weak clips and the close replay is the outer part of the crop, from about 0.5 box widths to the crop edge (0.65 to 0.85 on large faces) (corrected after review, handoff 26). `sweep_tilt` still moves at `m` 1.0 (40.1 %) because its `4 V1SE` crop reaches 1.5 box widths. Shifting the whole frame (T5) leaves the good and attack clips near T0, except `sweep_lossless` with
the right shift (95.6 to 64.9 %). It changes the weak clips both ways (`swap_photo_P0` real part 60 to 92 and 96 %,
`real_cardigan_P0` 32.6 to 28.3 and 19.6 %), so where the face sits in the frame matters for some recordings.

**What each model sees: the effective crop on these clips** (added after review, handoff 25; private script
`crop_scale.py`). Each model's crop is its scale times the box, around the box centre, on the frame squashed to 3:4
(360 by 480 for these 640 by 480 clips), shrunk when it would not fit (`effective_scale`). Reach = (scale - 1) / 2,
the distance the crop extends beyond each side of the box in box widths (ignoring the shift that keeps the crop
inside the image). Faces 85 px or wider in the frames E26 scored; median (min to max).
| clip | box width px | `2.7 V2` scale | reach | `4 V1SE` scale | reach |
|---|---|---|---|---|---|
| `far_upright_P0` | 130 (91 to 197) | 2.70 (2.40 to 2.70) | 0.85 | 3.68 (2.40 to 4.00) | 1.34 |
| `sweep_lossless` | 108 (85 to 169) | 2.70 (2.70 to 2.70) | 0.85 | 4.00 (2.77 to 4.00) | 1.50 |
| `sweep_tilt` | 115 (89 to 162) | 2.70 (2.70 to 2.70) | 0.85 | 4.00 (2.85 to 4.00) | 1.50 |
| `real_cardigan_P0` | 192 (189 to 204) | 2.29 (2.20 to 2.36) | 0.65 | 2.29 (2.20 to 2.36) | 0.65 |
| `swap_photo_P0` real | 173 (153 to 193) | 2.70 (2.52 to 2.70) | 0.85 | 2.77 (2.52 to 3.13) | 0.88 |
| `spoof_screen_fullframe_P0` | 185 (140 to 237) | 2.53 (2.02 to 2.70) | 0.77 | 2.53 (2.02 to 3.40) | 0.77 |
| `spoof_screen_close_P0` | 160 (85 to 206) | 2.70 (2.31 to 2.70) | 0.85 | 3.07 (2.31 to 4.00) | 1.04 |
| `spoof_photo_P0` | 224 (110 to 258) | 2.58 (2.09 to 2.70) | 0.79 | 2.58 (2.09 to 4.00) | 0.79 |

For faces about 110 px wide the `4 V1SE` crop is not capped and reaches 1.5 box widths; the `2.7 V2` crop reaches
0.85. For faces of 170 px and more both crops are capped by the frame height (480 px), so both models see the same
region. On `real_cardigan_P0` that region ends 0.65 box widths beyond the box: replacing pixels from 1.0 box widths
outward cannot change anything either model sees, and the unchanged T1 `m` 1.0 value there (32.6 %) is geometry, not
evidence about what lies beyond 1.0. So on the large faces the decisive region is "from 0.5 box widths to the edge of
the crop" (0.65 to 0.85), and only on the ~110 px faces does the `4 V1SE` crop see the whole band to 1.0 and beyond.

**Outcome rules.** Context drives the weak clips: T1 m 0.5 moves the live share by 77.3, 67.4 and 40.0 points (3 of 3,
rule 30 points on 2). Context is protective: T1 at every m and T3 raise the fake-face live share by 10 points or more,
or add events (close screen with T1 m 0.5: 0 to 51 events at 3 fps). **Outcome B: no variant.**

**Least harmful transform.** No transform lifts two weak clips by 20 points without a cost elsewhere:
| transform | weak clips (points) | good clips (points) | added attack events at 3 fps |
|---|---|---|---|
| T1 m 0.5 (strongest) | +77.3, +67.4, +40.0 | 0.0, +4.4 | +39, +51, 0 |
| T4 x0.5 | +59.9, +65.2, +40.0 | 0.0, +4.4 | +35, +3, 0 |
| T4 x1.5 (least harmful on attacks) | -18.0, +21.7, +28.0 | 0.0, -37.6 | -13, 0, 0 |
| T5 left (no attack cost) | 0.0, -4.3, +32.0 | 0.0, -2.2 | -2, 0, 0 |

**Reading.** The surroundings alone decide much of the verdict, on real faces and on attacks. The context the models
see is also what stops the screen attacks. Replacing the context with a smooth extension of the face region
(T1) makes weak real faces live and also makes the close screen attack live on every frame. Two findings matter
beyond this test, both simulated. (1) Darker surroundings (T4 x0.5, a plausible dim room behind the subject) let the
screen attacks through more often: fullframe 15 to 50 events, close 0 to 3 events at 3 fps. (2) A flat uniform
surroundings (T2) makes every real face fail, 0 %. Like the E25 grey padding, this fails safe, and a real plain wall
has texture and noise, so the optional `real_plainwall_P0` clip is the test of it. `spoof_photo_P0` stays rejected
under every transform.

## 7zq. Which stage gives out first under each condition? (E27, recogniser under degradation, 2026-12-16)

Method in [D37](../decisions.md#d37-which-stage-gives-out-first-under-degradation-detector-and-recogniser-tie-e27),
fixed before any run. Simulated degradations of two recorded clips (`far_upright_P0`, `sweep_lossless`, 0 to 20 s,
every 10th frame). The box comes from the shipped detector on the undegraded frame, so the recogniser is measured
alone. 103 frames have a base box (43 of 60 and 60 of 60). A frame without an encoding counts as a miss. Scripts
`e27.py` and `e27_analysis.py`, distances and the enrolled embedding stay in my private folder. i5-4570, CPU only, 3
cores; the two clip files were written at 20:03 and 20:13 (file times).

**Genuine side** (both clips pooled, 103 frames per row; only rows where something changes are shown, all other
levels give 100 % below 0.6).
| level | below 0.6 | below 0.5 | median distance |
|---|---|---|---|
| base | 100.0 % | 100.0 % | 0.269 |
| dim1 / dim2 / dim3 | 99.0 / 70.9 / 0.0 % | 94.2 / 28.2 / 0.0 % | 0.351 / 0.561 / 0.762 |
| gamma2.2 / gamma3.0 | 99.0 / 76.7 % | 96.1 / 33.0 % | 0.381 / 0.552 |
| crf35 / crf42 | 93.2 / 66.0 % | 75.7 / 13.6 % | 0.440 / 0.573 |
| contrast0.3 | 88.3 % | 32.0 % | 0.556 |
| ramp0.15 | 100.0 % | 96.1 % | 0.385 |
| noise20 | 98.1 % | 80.6 % | 0.400 |

Blur 1 to 3, gain up to 3.0, colour casts, contrast 0.5 and 0.7, light ramp and noise 5 and 10 all stay at 100 %
below 0.6. In every failing case, `sweep_lossless` falls first (dim2 51.7 %, gamma3.0 60.0 %, crf42 46.7 %;
`far_upright_P0` 97.7, 100 and 93.0 %).

**Face-width sweep, embedder only.** The whole undegraded frame was rescaled and the stored box (shipped detector on
the original frame) was scaled with it; the detector was not run on the rescaled frame. The result is about the
dlib embedder, which aligns and resamples the face itself, not about the pipeline: 100 % below 0.6 and below 0.5 at
every width from 40 to 150 px, median distance 0.291 at 40 px and 0.263 to 0.272 from 55 px up. Whether the
detector finds a 40 px face is not tested here, and the 85 px liveness gate rejects such faces anyway.

**Impostor side.** 6 113 cached LFW embeddings of 5 716 people against the enrolled P0 embedding (one):
| tolerance | images matching P0 | people matching P0 |
|---|---|---|
| 0.6 (`match_tolerance`) | 36 (0.59 %) | 36 (0.63 %) |
| 0.5 | 1 (0.02 %) | 1 (0.02 %) |

Smallest impostor distance 0.499, 1st percentile 0.617. With an attendance list of a few people, 0.6 lets a stranger
match P0 about 6 times in 1 000. 0.5 would cut that to about 2 in 10 000 but loses genuine frames under dim2,
gamma3.0, crf35 and contrast0.3.

**Limiting stage, all 24 E20 levels and the undegraded base** (a stage fails below 90 %; detector = E20 detection
rate of the shipped `small` detector, liveness = E20 live share of faces 85 px or wider, recogniser = this test; both
clips pooled). Tie-break, fixed in D37 before the run: when several stages fail at a level, the limiting stage is the
one with the lowest share. A second rule is shown for comparison: the first failing stage in pipeline order
(detector, then liveness, then recogniser).
| level | detector | liveness | recogniser | limiting (lowest share, D37 rule) | first failing stage in pipeline order |
|---|---|---|---|---|---|
| base | 86.5 % | 98.0 % | 100.0 % | detector | detector |
| dim1 | 62.2 % | 96.4 % | 99.0 % | detector | detector |
| dim2 | 64.2 % | 5.8 % | 70.9 % | liveness | detector |
| dim3 | 52.2 % | 13.4 % | 0.0 % | recogniser | detector |
| gamma1.6 | 71.2 % | 100.0 % | 100.0 % | detector | detector |
| gamma2.2 | 95.0 % | 100.0 % | 99.0 % | none | none |
| gamma3.0 | 100.0 % | 100.0 % | 76.7 % | recogniser | recogniser |
| blur1 | 99.8 % | 98.0 % | 100.0 % | none | none |
| blur2 | 100.0 % | 95.2 % | 100.0 % | none | none |
| blur3 | 100.0 % | 91.8 % | 100.0 % | none | none |
| crf28 | 100.0 % | 99.2 % | 100.0 % | none | none |
| crf35 | 100.0 % | 96.0 % | 93.2 % | none | none |
| crf42 | 100.0 % | 100.0 % | 66.0 % | recogniser | recogniser |
| contrast0.7 | 100.0 % | 98.5 % | 100.0 % | none | none |
| contrast0.5 | 100.0 % | 99.8 % | 100.0 % | none | none |
| contrast0.3 | 100.0 % | 100.0 % | 88.3 % | recogniser | recogniser |
| gain1.5 | 95.8 % | 95.8 % | 100.0 % | none | none |
| gain2.0 | 97.2 % | 95.9 % | 100.0 % | none | none |
| gain3.0 | 96.5 % | 91.7 % | 100.0 % | none | none |
| ramp0.5 | 97.2 % | 100.0 % | 100.0 % | none | none |
| ramp0.3 | 97.2 % | 100.0 % | 100.0 % | none | none |
| ramp0.15 | 97.5 % | 100.0 % | 100.0 % | none | none |
| warm | 35.5 % | 100.0 % | 100.0 % | detector | detector |
| cool | 100.0 % | 95.0 % | 100.0 % | none | none |
| strongwarm | 36.2 % | 100.0 % | 100.0 % | detector | detector |

Noise 5, 10 and 20 have no E20 numbers: recogniser 100, 100 and 98.1 %. On `far_upright_P0` the shipped detector finds
no face in warm and strong warm (detection 0), so the liveness for those two levels comes from `sweep_lossless`
alone. The base row fails on the detector because the `far_upright_P0` face is small for `small` (known from E20).

**Reading.** Over the 24 E20 levels the D37 rule gives a tie: detector 4 (dim1, gamma 1.6, warm, strong warm),
recogniser 4 (dim3, gamma 3.0, CRF 42, contrast 0.3), liveness 1 (dim2), none 15. The detector also fails at the
undegraded base of `far_upright_P0`. In pipeline order the detector comes first at 6 levels and the recogniser at 3.
The two stages fail at different conditions: the detector already at mild ones (light dimming, gamma 1.6, colour
casts, a small face), the recogniser only at the harshest ones, where the detector or liveness often fails as well.
How often each condition occurs in a real room is not measured, so the data do not rank the two stages.

## 7zr. Do the weak recordings have the brightest surroundings? (E28, between-clip test of H1, 2026-12-16)

Method and rule in [D39](../decisions.md#d39-do-the-weak-recordings-have-the-brightest-surroundings-e28-between-clip-test-of-h1),
fixed before the statistics were read. Stored boxes of the 25 clips with a face. E25 definitions: face luma = mean
grey in the box; ring = mean grey of the region 1.6 times the box around its centre, minus the box. Medians over
every 5th frame. Live share = faces 85 px or wider at stored liveness 0.5 or more, all frames. Scripts `e28.py` and
`e28_analysis.py` and the per-clip numbers stay in my private folder. i5-4570, CPU only, no models run (decode and
statistics only).

**Where the ring lies** (added after review, handoff 25). The ring is the square of 1.6 box widths around the box
centre minus the box, so it covers the first 0.3 box widths beyond the box edge. E26 places the decisive pixels in
the outer part of the crop, from about 0.5 box widths to the crop edge (0.65 to 0.85 on large faces), so E28 measured brightness closer to the face than
that band. The null result holds for the ring; E30 measures in the band.

| real unit | faces 85 px+ | live share | face luma | ring | face minus ring | face width |
|---|---|---|---|---|---|---|
| `real_nocardigan_P0` | 451 | 0.4 % | 67.2 | 76.1 | -9.0 | 192 |
| `sweep_tilt` | 1708 | 17.5 % | 72.1 | 79.5 | -4.6 | 115 |
| `real_cardigan_P0` | 451 | 29.7 % | 66.4 | 84.7 | -17.8 | 192 |
| `swap_photo_P0` real part | 248 | 41.9 % | 56.3 | 57.1 | -0.5 | 172 |
| `sweep_dim` | 1347 | 68.3 % | 81.3 | 74.5 | 4.9 | 123 |
| `sweep_lossless` | 1787 | 96.1 % | 63.6 | 52.5 | 12.9 | 108 |
| `far_upright_2_P0` | 737 | 96.2 % | 66.4 | 55.3 | 10.5 | 79 |
| `tilt_nolamp_glasses_P0` | 1144 | 96.9 % | 57.1 | 39.8 | 16.9 | 132 |
| `tilt_lamp_glasses_P0` | 1116 | 97.4 % | 70.9 | 58.1 | 12.5 | 138 |
| `sweep_stream` | 1766 | 97.9 % | 63.6 | 52.4 | 13.0 | 108 |
| `tilt_nolamp_noglasses_P0` | 1184 | 99.2 % | 64.2 | 51.6 | 12.9 | 149 |
| `accessories_P0` | 1452 | 99.2 % | 71.1 | 91.3 | -17.4 | 163 |
| `tilt_lamp_noglasses_P0` | 1050 | 99.5 % | 68.7 | 41.8 | 26.2 | 132 |
| `pose_grid_P0` | 1431 | 99.7 % | 67.7 | 86.2 | -16.4 | 168 |
| `backlight_P0` | 723 | 99.9 % | 53.4 | 74.6 | -21.0 | 112 |
| `tilt_backlight_P0` | 1098 | 99.9 % | 53.4 | 63.4 | -10.7 | 110 |
| `far_upright_P0` | 1502 | 100.0 % | 70.1 | 66.4 | 4.0 | 130 |
| `far_upright_3_backlight_P0` | 1231 | 100.0 % | 53.0 | 82.5 | -30.3 | 98 |

| attack unit | faces 85 px+ | live share | face luma | ring | face minus ring | face width |
|---|---|---|---|---|---|---|
| `spoof_photo_brightness_P0` | 0 | n/a | 129.3 | 148.6 | -18.4 | 70 |
| `spoof_photo_held_by_P0` | 9 | 0.0 % | 82.3 | 134.2 | -50.2 | 65 |
| `spoof_screen_close_P0` | 556 | 0.0 % | 113.0 | 163.6 | -49.1 | 158 |
| `spoof_photo_P0` | 392 | 0.0 % | 143.3 | 154.6 | -11.5 | 224 |
| `spoof_photo_small_P0` | 39 | 0.0 % | 110.2 | 131.0 | -20.6 | 80 |
| `swap_photo_P0` fake part | 505 | 0.4 % | 69.7 | 64.4 | 4.8 | 167 |
| `spoof_screen_P0` | 46 | 37.0 % | 80.8 | 114.1 | -34.6 | 76 |
| `spoof_screen_fullframe_P0` | 941 | 53.9 % | 125.5 | 155.4 | -28.9 | 185 |

Note: the `swap_photo_P0` real part is 41.9 % here (shipped detector, all 248 faces 85 px or wider in 0 to 12 s). E26
used every 10th frame (60.0 % of 25), and E24 used `small_then_full` (59.5 %).

**Test among the 18 real units** (Spearman rho with a bootstrap 95 % interval, 2 000 resamples of units; rank 1 = the
riskiest unit, top third = ranks 1 to 6).
| statistic | rho with live share | interval | risky end | `sweep_tilt` | `real_cardigan_P0` | `swap_photo_P0` real | rule met |
|---|---|---|---|---|---|---|---|
| ring luminance | +0.03 | [-0.47, +0.45] | bright | 5 | 3 | 12 | no |
| face minus ring | -0.19 | [-0.62, +0.41] | negative | 8 | 3 | 9 | no |

Without `sweep_stream` (the same recording as `sweep_lossless`, 17 units): rho +0.03 [-0.47, +0.47] and -0.20
[-0.64, +0.39], the same ranks, rule not met. **H1 is not supported.**

**Reading.** Between clips, the brightness of the surroundings does not separate the weak recordings from the good
ones. The three backlight clips have the darkest faces against their surroundings (face minus ring -10.7 to -30.3) and
are 99.9 to 100 % live. `accessories_P0` and `pose_grid_P0` have bright rings (91.3 and 86.2) and are 99 % live. For
face minus ring the correlation has the opposite sign to H1, and for the ring it is near 0. With 18 units the
intervals are wide, so a weak effect is not excluded, but there is no sign of the strong one H1 needs. This does not
contradict E26: there, a brightness change of the surroundings was applied to the same face pixels. Between real
clips many things change together (scene layout, clothing, pose, distance), and brightness alone does not predict the
verdict. D23 (nothing separates live from not-live inside a recording) stands. The controlled bright and dark
background clips are not proposed.

## 7zs. Should `match_tolerance` change? Evidence for the owner (D38 memo, 2026-12-16)

Method in [D38](../decisions.md#d38-should-match_tolerance-change-a-decision-memo-no-default-change), fixed before the
analyses. Genuine distances from E27 (P0, two clips, 103 frames per level). Roster curve from the 6 113 cached LFW
embeddings of 5 716 people (D15): 200 random rosters per N, one random image each, probes = all images of people not
on the roster. Script `d38_analysis.py` and the distances stay in my private folder. No default is changed here.

**What the roster numbers are** (added after review, handoff 25). A finding about the shipped system at its default
tolerance, at the frame level: single LFW photos as probes, random LFW people as the roster, one photo each, no vote.
It is not the rate at which a stranger standing at the camera is logged as somebody else; part 3 measures that with
the friend clips. The "63 per 10,000" in the README is the N = 1 case for P0: one enrolled person.

**1. Genuine side** (share of P0 frames below each tolerance; only levels where a tolerance changes something).
| level | below 0.6 | below 0.55 | below 0.5 | median |
|---|---|---|---|---|
| base | 100.0 % | 100.0 % | 100.0 % | 0.269 |
| dim1 | 99.0 % | 98.1 % | 94.2 % | 0.351 |
| dim2 | 70.9 % | 43.7 % | 28.2 % | 0.561 |
| gamma2.2 | 99.0 % | 99.0 % | 96.1 % | 0.381 |
| gamma3.0 | 76.7 % | 49.5 % | 33.0 % | 0.552 |
| crf35 | 93.2 % | **83.5 %** | **75.7 %** | 0.440 |
| crf42 | 66.0 % | 40.8 % | 13.6 % | 0.573 |
| contrast0.3 | 88.3 % | 48.5 % | 32.0 % | 0.556 |
| ramp0.15 | 100.0 % | 99.0 % | 96.1 % | 0.385 |
| noise20 | 98.1 % | 90.3 % | **80.6 %** | 0.400 |

dim3 is 0 % at every tolerance. The other 17 levels stay at 98 % or more at every tolerance. In bold: below 90 % at a
tolerance but not at 0.6 (crf35 at 0.55 and 0.5, noise20 at 0.5). Where 0.6 already fails, a lower tolerance fails
harder (contrast0.3: 88.3 to 48.5 % at 0.55).

**2. Roster curve** (share of stranger images that match at least one of N enrolled people; mean over 200 rosters.
In brackets the 2.5 and 97.5 percentiles over the 200 rosters: how much one roster can differ from another, not a
confidence interval of the mean. The standard error of the mean over rosters is 0.04 to 0.14 points.)
| N enrolled | tolerance 0.6 | tolerance 0.55 | tolerance 0.5 |
|---|---|---|---|
| 1 | 0.51 % [0.03, 2.32] | 0.10 % [0.00, 0.71] | 0.02 % [0.00, 0.18] |
| 5 | 2.63 % [0.74, 6.05] | 0.61 % [0.05, 2.59] | 0.13 % [0.00, 1.07] |
| 10 | 4.90 % [2.29, 8.28] | 1.02 % [0.21, 2.87] | 0.20 % [0.00, 1.02] |
| 30 | 13.70 % [9.81, 17.45] | 3.17 % [1.30, 5.23] | 0.68 % [0.07, 1.84] |
| 100 | 33.28 % [29.73, 36.36] | 8.31 % [5.79, 9.89] | 1.92 % [0.71, 3.06] |

The N = 1 figure (0.51 %) agrees with E27's 36 of 5 716 people (0.63 %) for P0. The roster rate grows almost in
proportion to N, so in a class of 30 at 0.6 about one stranger image in seven matches somebody.

**Per photo or per person** (added after review, handoff 25; private script `d38b.py`, same rosters). The table
counts every probe photo once. Weighting every stranger equally (the mean over people of the share of their photos)
changes the numbers by at most 0.11 points (N = 100 at 0.6: 33.39 against 33.28 %; N = 30 at 0.55: 3.22 against
3.17 %). The cache holds at most 3 photos per person and only 200 of the 5 716 people have more than one. LFW itself
has people with hundreds of photos; the cache (D15) does not, so the two weightings cannot differ much here.

**Genuine side in ordinary conditions** (added after review, handoff 25). P0's match distance on the 18 real units of
E28 (stored results, every frame, largest face with an encoding; the set holds only P0, so every distance is P0's).
| unit | frames | median | 95th pct | max | at 0.5 or more | at 0.55 or more | at 0.6 or more |
|---|---|---|---|---|---|---|---|
| `sweep_lossless` | 1801 | 0.293 | 0.359 | 0.476 | 0.0 % | 0.0 % | 0.0 % |
| `sweep_stream` | 1801 | 0.297 | 0.370 | 0.450 | 0.0 % | 0.0 % | 0.0 % |
| `sweep_dim` | 1447 | 0.338 | 0.459 | 0.762 | 1.8 % | 0.6 % | 0.1 % |
| `sweep_tilt` | 1708 | 0.296 | 0.382 | 0.547 | 0.2 % | 0.0 % | 0.0 % |
| `far_upright_P0` | 1502 | 0.302 | 0.394 | 0.571 | 0.9 % | 0.2 % | 0.0 % |
| `far_upright_2_P0` | 1801 | 0.364 | 0.451 | 0.524 | 0.2 % | 0.0 % | 0.0 % |
| `far_upright_3_backlight_P0` | 1694 | 0.451 | 0.569 | 0.683 | 27.6 % | 9.4 % | 1.5 % |
| `backlight_P0` | 1085 | 0.448 | 0.612 | 0.732 | 36.1 % | 22.1 % | 8.5 % |
| `tilt_backlight_P0` | 1166 | 0.459 | 0.573 | 0.664 | 24.5 % | 8.7 % | 2.2 % |
| `pose_grid_P0` | 1431 | 0.398 | 0.656 | 0.742 | 25.3 % | 17.1 % | 12.1 % |
| `accessories_P0` | 1452 | 0.392 | 0.626 | 0.747 | 11.4 % | 8.1 % | 6.4 % |
| `tilt_lamp_glasses_P0` | 1116 | 0.403 | 0.454 | 0.665 | 0.9 % | 0.9 % | 0.4 % |
| `tilt_lamp_noglasses_P0` | 1050 | 0.415 | 0.439 | 0.454 | 0.0 % | 0.0 % | 0.0 % |
| `tilt_nolamp_glasses_P0` | 1144 | 0.445 | 0.486 | 0.518 | 1.1 % | 0.0 % | 0.0 % |
| `tilt_nolamp_noglasses_P0` | 1184 | 0.416 | 0.444 | 0.478 | 0.0 % | 0.0 % | 0.0 % |
| `real_cardigan_P0` | 451 | 0.346 | 0.387 | 0.423 | 0.0 % | 0.0 % | 0.0 % |
| `real_nocardigan_P0` | 451 | 0.317 | 0.357 | 0.380 | 0.0 % | 0.0 % | 0.0 % |
| `swap_photo_P0` real part | 248 | 0.318 | 0.632 | 0.685 | 9.3 % | 8.1 % | 6.9 % |
| all 18 | 22532 | 0.360 | 0.534 | 0.762 | 7.8 % | 4.0 % | 1.9 % |

In front of a plain, evenly lit background the margin is wide (95th percentile 0.36 to 0.49, below 0.5 everywhere).
In backlight and in the pose and accessories clips it is narrow: a quarter to a third of the frames are at 0.5 or
more, and up to 22.1 % at 0.55 or more (`backlight_P0`).

**Does the vote still log P0?** Same stored results, only `match_tolerance` changed, cooldown 0 (private script
`d38c.py`). On each of the 14 units that log P0 at 0.6, the first log-in comes at the same time at 0.55 and at 0.5,
at 3 fps, 10 fps and every frame, with one exception: `backlight_P0` at 10 fps and 0.5 (1.7 s instead of 1.6 s). The number of streaks falls where the margin is narrow (at 3 fps, 0.6 / 0.55 /
0.5: `far_upright_3_backlight_P0` 118 / 111 / 87, `tilt_backlight_P0` 99 / 97 / 85, `pose_grid_P0` 105 / 98 / 82,
`backlight_P0` 64 / 64 / 62), so a person who stands only briefly in backlight is the case at risk. The 4 units with
no event at 0.6 (`sweep_tilt`, `real_cardigan_P0`, `real_nocardigan_P0`, the `swap_photo_P0` real part) have none
at any tolerance: liveness, not recognition, keeps them out. One person, one camera.

**3. The vote.** Single images cannot tell how often a stranger holds a match for 5 frames over 1.5 s. A look-alike
may hold it on every frame, and a chance match may not last. The friend clips will measure it (A and P1 against P0,
P0 against P1, at the three tolerances). The script is ready and was tried on a stand-in run; it runs when the clips
are copied. Added after review (handoff 25 section 7): the script also reports, for every streak that logs a name,
the mean match distance over the streak, for genuine streaks (P1 against the P1 set, P0 against the P0 set, plus the
14 stored P0 recordings that log) and stranger streaks, and how many stranger events lie at or above the lowest
genuine streak mean. That shows whether a rule on the streak's mean distance would separate them better than the
per-frame tolerance; it is evidence only, no new parameter. Tried on a stand-in run.

**4. Summary for the decision.**
| tolerance | genuine levels below 90 % (of 27) | false match, N = 10 | false match, N = 30 |
|---|---|---|---|
| 0.6 (default) | 5 | 4.90 % [2.29, 8.28] | 13.70 % [9.81, 17.45] |
| 0.55 | 6 (+ crf35) | 1.02 % [0.21, 2.87] | 3.17 % [1.30, 5.23] |
| 0.5 | 7 (+ crf35, noise20) | 0.20 % [0.00, 1.02] | 0.68 % [0.07, 1.84] |

**Recommendation.** 0.55 is the best trade-off on this evidence. It cuts the false-match rate about fourfold at every
roster size, and its genuine cost is one more failing level (CRF 35, 93.2 to 83.5 %) plus deeper losses where 0.6
already fails. 0.5 cuts false matches another fivefold, but it loses 10 to 25 points at three more levels. That is
too much with one enrolled picture per person. The vote-level check above (added after review) softens this: on P0's
ordinary recordings the first log-in time hardly changes even at 0.5 (0.1 s in one case). But the backlight frames already sit close to
0.5, so there is little room left for a second person or a worse camera. I recommend changing to 0.55 only after the
friend clips have run,
because the genuine side here is one person in two clips and LFW is web photos, not webcam frames. They give a second
genuine person (P1 against the P1 set) and the impostor numbers over time (part 3). Until then 0.6 stays. The owner
decides; the change would be one line in `config/params.yaml` and the README.

## 7zt. Can a prompted head turn be verified at our frame rate? (E29, design spike, 2026-12-16)

Method in [D40](../decisions.md#d40-can-a-prompted-head-turn-be-verified-at-our-frame-rate-e29-design-spike-no-product-code),
fixed before the run. No turn was prompted in any of these clips: the "deliberate" turns are the poses held in
`pose_grid_P0`, and the replay is the full-frame iPad video. Yaw from the dlib 68-landmark model and `solvePnP` on
stored boxes, thinned to 4.8 Hz. Scripts `e29.py` and `e29_analysis.py` and the yaw tracks stay in my private folder.
i5-4570, CPU only; the five yaw files were written from 21:45 to 21:46 (file times).

**Yaw at 4.8 Hz.**
| clip | samples with a face | yaw 5th to 95th percentile | noise (sd of yaw minus its 1 s median) |
|---|---|---|---|
| `sweep_lossless` | 289 | -5.6 to 9.0 | 2.24 |
| `sweep_tilt` | 274 | -15.2 to 5.3 | 4.31 |
| `far_upright_P0` | 237 | -13.3 to 10.6 | 4.53 |
| `pose_grid_P0` | 230 | -14.0 to 25.8 | 8.61 (includes the turns) |
| `spoof_screen_fullframe_P0` from 4 s | 154 | -53.2 to 17.7 | 7.98 |

**The poses in `pose_grid_P0`** (median yaw per 2 s): about +3 when facing the camera, -11 to -14 when turned left
(30 to 36 s), +14 to +16 when turned right (44 to 49 s), +20 to +28 further right (50 to 55 s). The shipped detector
lost the face in much of the strongest turn (9 of 60 frames with a face at 50 to 52 s, 31 at 52 to 54 s, 22 at 54 to
56 s). It also lost it with the chin raised furthest (12 to 16 s, 0 faces).

**Turn rule on `pose_grid_P0`** (2 consecutive samples 25 degrees beyond the 1 s baseline, within 3 s). The left turn
(about 15 degrees) never passes. The right turn at 43 s passes, 1.03 s after the yaw first left the baseline
(amplitude 28 degrees). The other three passing episodes, at 56 to 58 s, follow single-frame landmark outliers (yaw up
to 78 degrees in a frame) and the return from the far right, so they are not clean turns.

**False pass without a prompted turn.** How the challenges were built (stated after review, handoff 25): a challenge
starts every 0.5 s, from 1 s after the first sample (for the replay from 5 s, since its replay part starts at 4 s)
until 3 s before the last sample, once in each direction, so two challenges per start time. Baseline = median yaw of
the samples in the 1 s before the start; a challenge with fewer than 3 such samples is skipped. Pass = 2 consecutive
samples at 4.8 Hz within the 3 s after the start, each 25 degrees or more beyond the baseline in the prompted
direction. Neighbouring windows overlap (3 s windows every 0.5 s), so the challenges are not independent and the
Wilson interval below, which treats them as independent, is too narrow.
| clip | challenges | passed | share [Wilson 95 %] |
|---|---|---|---|
| `sweep_lossless`, `sweep_tilt`, `far_upright_P0` | 622 | 0 | 0.0 % [0.0, 0.6] |
| `spoof_screen_fullframe_P0` | 112 | 21 | 18.8 % [12.6, 27.0] |

**What 18.8 % is.** A negative result for a mitigation that does not exist yet: the head-turn challenge is not built.
It is not a flaw of the shipped system. The shipped system's exposure to this replay is the 15 / 31 / 37 events of
log 7p and 7zp.

**k challenges in a row** (added after review, handoff 25; private script `e29b_analysis.py`). Challenges back to
back in non-overlapping 3 s windows: challenge j + 1 starts when window j ends, and its baseline is the last second
of window j. Each has a random direction. Every start time on the 0.5 s grid and all 2^k direction sequences count
equally; the sequence passes only if all k challenges pass.
| clips | k = 1 | k = 2 | k = 3 |
|---|---|---|---|
| `sweep_lossless`, `sweep_tilt`, `far_upright_P0` (no turn) | 0 of 622 | 0 of 1 092 | 0 of 1 896 |
| `spoof_screen_fullframe_P0` | 21 of 112 (18.8 %) | 5 of 184 (2.7 %) | 0 of 296 (0.0 %) |

The replay's rate falls about as the single rate to the power k: 2.7 % measured at k = 2 against 3.5 % from
0.188 squared. 0 of 296 at k = 3 does not show that three challenges stop the replay. The replay part is about 32 s
long, so the 296 sequences come from overlapping start times inside about three independent 9 s stretches; the
product estimate is 0.7 %. The genuine side of a sequence was not measured: `pose_grid_P0` holds one clean turn and no
prompted sequence. So a sequence may work against this replay; whether real people pass it is unknown until
prompted turns are recorded.

The replayed video moves: its yaw has medians of -23 to -24 degrees for whole 3 s stretches (10 to 13 s and 34 to 40
s), with single values to -64.

**Answer.** Not yet with this rule. When a real person turns 25 degrees or more and the face stays detected, the
turn is seen about 1 s after it starts at 4.8 Hz. Real people who did not turn never passed (0 of 622). But (1) the
replay alone passes 18.8 % of random challenges, because the replayed face moves and its landmarks jump; (2) single
landmark outliers can fake a turn; (3) in this clip a held head turn was 15 to 28 degrees, and the detector loses
the face at the strongest turns. A design that might work, still to be tested: a smaller turn (about 15 degrees)
followed by a return to the centre, in a random direction, with outlier rejection (a median over 3 samples) and
2 to 3 challenges in a row. For the replay, 2 and 3 challenges in a row were then measured (table above: 2.7 % and
0 of 296, the latter from few independent stretches). Prompted turns must be recorded before any branch.

## 7zu. Which part of the near-head band carries the surroundings effect? (E30, band ablation, 2026-12-17)

Method and rules in [D42](../decisions.md#d42-which-part-of-the-near-head-band-carries-the-surroundings-effect-and-which-property-e30),
fixed before the run (commit `badb103`). Band = between the box grown by 0.5 and by 1.0 box widths; the band pixels
(or one part of it) are replaced by the T1 `m` 0.5 picture, everything else stays original. Real clips every 10th
frame, attack clips every frame. Faces 85 px or wider; live = mean of the two models at 0.5 or more. Scripts `e30.py`,
`e30_analysis.py`, `e30_stats.py` and the per-frame scores stay in my private folder. i5-4570, CPU only; the run took
11 minutes (log times 00:05:03 to 00:16:03). T0 reproduces the stored liveness (largest difference 0.000001).

**Part 1: live share by part of the band** (in brackets `2.7 V2` / `4 V1SE`; attacks: events at 3 fps / 10 fps /
every frame, cooldown 0).
| variant | `sweep_tilt` (weak) | `real_cardigan_P0` (weak) | `swap_photo_P0` real (weak) | `spoof_screen_close_P0` | `spoof_screen_fullframe_P0` |
|---|---|---|---|---|---|
| T0 | 21.5 (7.6 / 45.3) | 32.6 (41.3 / 21.7) | 60.0 (80.0 / 36.0) | 0.0, 0 / 0 / 0 | 53.9, 15 / 31 / 37 |
| B-all | 70.3 (78.5 / 57.6) | 100.0 (100.0 / 100.0) | 100.0 (100.0 / 72.0) | 54.7, 11 / 30 / 89 | 83.4, 43 / 157 / 397 |
| B-top | 30.8 (20.9 / 47.1) | 30.4 (41.3 / 26.1) | 76.0 (88.0 / 36.0) | 16.0, 3 / 3 / 5 | 66.8, 21 / 60 / 151 |
| B-bottom | 76.2 (76.7 / 68.6) | 100.0 (100.0 / 100.0) | 92.0 (96.0 / 96.0) | 0.0, 0 / 0 / 0 | 65.4, 18 / 53 / 163 |
| B-left | 21.5 (16.3 / 37.8) | 71.7 (65.2 / 67.4) | 20.0 (72.0 / 16.0) | 0.5, 0 / 0 / 0 | 71.5, 27 / 50 / 137 |
| B-right | 54.7 (37.2 / 65.7) | 34.8 (39.1 / 28.3) | 88.0 (92.0 / 80.0) | 0.7, 0 / 0 / 0 | 72.3, 24 / 80 / 234 |
| B-inner (0.5 to 0.75) | 9.3 (1.2 / 57.6) | 100.0 (91.3 / 100.0) | 80.0 (88.0 / 36.0) | 2.9, 0 / 0 / 0 | 43.5, 5 / 23 / 106 |
| B-outer (0.75 to 1.0) | 31.4 (26.7 / 35.5) | 32.6 (45.7 / 19.6) | 12.0 (32.0 / 4.0) | 1.8, 0 / 0 / 0 | 35.1, 2 / 14 / 17 |

Good and control clips: `far_upright_P0` stays at 97.4 to 100 % in every variant, `sweep_lossless` at 95.6 to 100 %
except B-inner (55.8 %); the three backlight clips stay at 99.1 to 100 % in every variant. `spoof_photo_P0` stays at
0 events in every variant.

**Share of the B-all change carried by each part** (rule: 60 % or more carries it).
| clip | B-all change | top | bottom | left | right | inner | outer |
|---|---|---|---|---|---|---|---|
| `sweep_tilt` | +48.8 | 0.19 | **1.12** | 0.00 | **0.68** | -0.25 | 0.20 |
| `real_cardigan_P0` | +67.4 | -0.03 | **1.00** | 0.58 | 0.03 | **1.00** | 0.00 |
| `swap_photo_P0` real | +40.0 | 0.40 | **0.80** | -1.00 | **0.70** | 0.50 | -1.20 |
| `spoof_screen_close_P0` | +54.7 | 0.29 | 0.00 | 0.01 | 0.01 | 0.05 | 0.03 |

**Outcome by the rule: distributed.** The bottom sector carries the effect on all three weak real clips (and the right
sector on two), but no single sector carries it on the close replay: there only the whole band moves it (0 to 54.7 %
live, 11 events at 3 fps); the top sector gives a third of that. So the weak real clips are decided below the face
(neck, shoulders, clothing), while the close replay is decided by the band as a whole, where the edge of the device
lies on every side. On `real_cardigan_P0` the inner half alone carries everything, as expected from its crop, which
ends 0.65 box widths beyond the box (log 7zp). On the `swap_photo_P0` real part the outer half and the left sector
push the other way (60 to 12 and 20 %).

B-all is weaker than T1 at `m` 0.5 where a crop reaches beyond 1.0 box widths (`sweep_tilt` 70.3 against 98.8 %,
the close replay 54.7 against 100 %): for the `4 V1SE` crop on faces about 110 px wide, pixels beyond the band also
count.

**Part 2: properties of the band against the live share** (18 real units of E28, every 5th frame, medians per unit;
Spearman with a bootstrap 95 % interval; risky end = high).
| statistic | whole band (the rule): rho [95 %] | weak ranks (of 18) | bottom sector (exploratory): rho [95 %] | weak ranks |
|---|---|---|---|---|
| mean luminance | +0.20 [-0.30, +0.63] | 16, 4, 15 | -0.42 [-0.79, +0.17] | 7, 8, 15 |
| luminance standard deviation | +0.20 [-0.40, +0.66] | 9, 7, 6 | **-0.66 [-0.91, -0.16]** | **1, 3**, 16 |
| mean Sobel gradient | -0.14 [-0.59, +0.40] | 5, 8, 16 | -0.16 [-0.63, +0.39] | 13, 3, 12 |
| dark pixels (luma below 60) | -0.17 [-0.56, +0.26] | 4, 12, 5 | +0.32 [-0.28, +0.72] | 9, 13, 3 |
| colour distance to the face (CIELAB) | +0.27 [-0.27, +0.64] | 16, 6, 8 | -0.02 [-0.49, +0.46] | 3, 12, 18 |

Weak ranks in the order `sweep_tilt`, `real_cardigan_P0`, `swap_photo_P0` real; 1 = highest value, top third = 1 to 6.

**H2 is not supported.** In the whole band no statistic comes near |rho| 0.6. The bottom sector was chosen after part 1
had been read, so it is exploratory and outside the rule. There one lead stands out: the more the brightness varies
below the face, the lower the live share (rho -0.66, interval excluding 0), with `sweep_tilt` and `real_cardigan_P0`
at ranks 1 and 3. The `swap_photo_P0` real part (rank 16) does not fit, and 18 units from one person and one room give
a wide interval. Brightness, edges, dark clothing and colour contrast to the face do not explain the weak clips on
their own.

## 7zv. Which of the two liveness models carries the surroundings dependence? (E31, 2026-12-17)

Method in [D43](../decisions.md#d43-which-of-the-two-liveness-models-carries-the-surroundings-dependence-e31). No model
was run: the per-model "real" probabilities come from the stored `*_models.csv` (every frame, largest face, faces 85
px or wider; their mean reproduces the stored liveness to 0.000001 on all 26 units), from E26 and E30 for the
surroundings variants, and from E25 for LFW. Live at 0.5 or more; attacks: events at 3 fps / 10 fps / every frame,
cooldown 0. Script `e31_analysis.py` stays in my private folder.

**At T0, real units** (live share, %).
| unit | mean (shipped) | `2.7 V2` alone | `4 V1SE` alone | min | max | 0.25 x 2.7 + 0.75 x 4 |
|---|---|---|---|---|---|---|
| `sweep_tilt` (weak) | 17.5 | 7.2 | 44.2 | 4.3 | 47.1 | 34.1 |
| `real_cardigan_P0` (weak) | 29.7 | 35.3 | 26.2 | 11.1 | 50.3 | 23.3 |
| `swap_photo_P0` real (weak) | 41.9 | 56.5 | 26.6 | 17.7 | 65.3 | 30.2 |
| `real_nocardigan_P0` | 0.4 | 10.9 | 0.0 | 0.0 | 10.9 | 0.0 |
| `sweep_dim` | 68.3 | 50.1 | 74.8 | 45.0 | 80.0 | 73.4 |
| `sweep_lossless` | 96.1 | 45.4 | 99.8 | 45.4 | 99.8 | 99.6 |
| `far_upright_2_P0` | 96.2 | 48.4 | 100.0 | 48.4 | 100.0 | 100.0 |
| `tilt_lamp_glasses_P0` | 97.4 | 96.4 | 83.7 | 80.5 | 99.6 | 88.4 |
| `tilt_lamp_noglasses_P0` | 99.5 | 86.4 | 92.6 | 79.0 | 100.0 | 96.0 |
| `backlight_P0` | 99.9 | 100.0 | 97.2 | 97.2 | 100.0 | 97.9 |
| `sweep_stream` | 97.9 | 54.1 | 99.8 | 54.1 | 99.8 | 99.8 |
| the other 7 real units | 96.9 to 100 | 91.4 to 100 | 96.0 to 100 | 90.2 to 100 | 97.8 to 100 | 96.6 to 100 |

**At T0, attack units** (fake live share, %; events).
| unit | mean (shipped) | `2.7 V2` alone | `4 V1SE` alone | min | max |
|---|---|---|---|---|---|
| `spoof_screen_fullframe_P0` | 53.9; 15 / 31 / 37 | 53.0; 16 / 44 / 124 | 55.7; 3 / 7 / 13 | 39.4; 2 / 3 / 4 | 69.3; 20 / 55 / 163 |
| `spoof_screen_P0` | 37.0; 0 | 65.2; 0 | 2.2; 0 | 2.2; 0 | 65.2; 0 |
| `spoof_screen_close_P0` | 0.0; 0 | 1.8; 0 | 0.5; 0 | 0.0; 0 | 2.3; 0 |
| the five photo units (no face 85 px+ in `spoof_photo_brightness_P0`) | 0.0 to 0.4; 0 | 0.0 to 2.0; 0 | 0.0; 0 | 0.0; 0 | 0.0 to 2.0; 0 |

LFW live share, `L43` / `P640`: mean 91.1 / 84.5, `2.7 V2` 90.8 / 78.5, `4 V1SE` 89.5 / 86.3, min 86.1 / 74.0, max
94.1 / 90.8, 0.75/0.25 90.9 / 80.4, 0.25/0.75 90.2 / 86.3.

**Acceptance (handoff 23 section 4, (a) to (d) against the shipped mean; (e) needs the friend clips).** No rule passes.
| rule | (a) weak +20 (of 3) | (b) real units down more than 2 | (c) attacks worse | (d) LFW down more than 1 |
|---|---|---|---|---|
| `2.7 V2` alone | 0 | 9 | full-frame, `spoof_screen_P0` | `P640` |
| `4 V1SE` alone | 1 | 3 (lamp clips -13.7 and -6.9, `backlight_P0` -2.7) | none | `L43` (-1.6) |
| min | 0 | 12 | none | both |
| max | 3 | none | full-frame (20 / 55 / 163), `spoof_screen_P0` (+28.2), close (+2.3) | none |
| 0.75 x 2.7 + 0.25 x 4 | 0 | 6 | full-frame, `spoof_screen_P0` | `P640` |
| 0.25 x 2.7 + 0.75 x 4 | 0 | 2 (lamp clips) | none | none |

**Under the surroundings variants** (live share, mean / `2.7 V2` / `4 V1SE`; close replay with events at 3 fps).
| clip | T0 | T1 `m` 0.5 | T1 `m` 1.0 | B-all | B-inner | B-outer |
|---|---|---|---|---|---|---|
| `sweep_tilt` | 21.5 / 7.6 / 45.3 | 98.8 / 78.5 / 93.6 | 40.1 / 7.6 / 69.8 | 70.3 / 78.5 / 57.6 | 9.3 / 1.2 / 57.6 | 31.4 / 26.7 / 35.5 |
| `real_cardigan_P0` | 32.6 / 41.3 / 21.7 | 100 / 100 / 100 | 32.6 / 41.3 / 21.7 | 100 / 100 / 100 | 100 / 91.3 / 100 | 32.6 / 45.7 / 19.6 |
| `swap_photo_P0` real | 60.0 / 80.0 / 36.0 | 100 / 100 / 100 | 60.0 / 84.0 / 48.0 | 100 / 100 / 72.0 | 80.0 / 88.0 / 36.0 | 12.0 / 32.0 / 4.0 |
| `spoof_screen_close_P0` | 0.0 (0) / 1.8 (0) / 0.5 (0) | 100 (51) / 99.3 (51) / 99.8 (51) | 3.4 (0) / 8.6 (0) / 4.5 (0) | 54.7 (11) / 68.7 (10) / 46.6 (11) | 2.9 (0) / 4.3 (0) / 1.4 (0) | 1.8 (0) / 12.6 (1) / 3.6 (0) |
| `spoof_screen_fullframe_P0` | 53.9 (15) / 53.0 (16) / 55.7 (3) | 94.8 (54) / 90.6 (47) / 96.5 (72) | 63.8 (19) / 59.0 (26) / 67.2 (8) | 83.4 (43) / 84.0 (37) / 79.4 (41) | 43.5 (5) / 36.5 (4) / 53.8 (14) | 35.1 (2) / 33.7 (3) / 39.4 (1) |

**Answer.** Neither model carries the dependence alone: replacing the surroundings from 0.5 box widths lifts both
models to 78.5 to 100 % on the weak clips and to 99.3 and 99.8 % on the close replay. They differ in where they fail
at T0. `2.7 V2` rejects many good recordings (45.4 to 54.1 % on the sweeps, 48.4 % on `far_upright_2_P0`), and the
mean rescues them through `4 V1SE`. `4 V1SE` alone would cut the full-frame replay to 3 / 7 / 13 events, but it fails
the lamp clips and one weak clip more. No combination rule passes (a) to (d), so no variant is specified. Every rule
that lifts the weak clips (max) also raises the screen attacks.

## 7zw. A second liveness cue: two public models on our clips (E32, 2026-12-17)

Survey and rules in [D44](../decisions.md#d44-a-second-liveness-cue-that-does-not-depend-on-the-surroundings-e32-survey-and-evaluation),
fixed before the run (commit `badb103`). Candidates, published preprocessing, no tuning: `anti-spoof-mn3` (OpenVINO
Open Model Zoo, ONNX, crop = the face box) and the facenox MiniFAS V2 SE model (ONNX, crop 1.5 times the box), both
trained on CelebA-Spoof, both run with OpenCV dnn. Stored boxes, largest face, every frame. Combination = live only if
the shipped cue and the candidate both say live. Model files, scripts (`e32_lib.py`, `e32.py`, `e32_analysis.py`) and
scores stay in my private folder; nothing is in the repository. i5-4570, CPU only; the run took 19 minutes (log times
00:16:12 to 00:34:46).

**Real units** (live share of faces 85 px or wider, %).
| unit | shipped | `mn3` alone | shipped and `mn3` | facenox alone | shipped and facenox |
|---|---|---|---|---|---|
| `sweep_lossless` | 96.1 | 6.0 | 5.9 | 3.2 | 3.2 |
| `sweep_stream` | 97.9 | 67.4 | 65.9 | 89.1 | 87.0 |
| `sweep_dim` | 68.3 | 36.7 | 20.0 | 55.4 | 45.1 |
| `sweep_tilt` (weak) | 17.5 | 4.0 | 0.2 | 2.0 | 0.6 |
| `far_upright_P0` | 100.0 | 9.9 | 9.9 | 36.0 | 36.0 |
| `far_upright_2_P0` | 96.2 | 0.0 | 0.0 | 28.2 | 27.8 |
| three backlight clips | 99.9 to 100 | 0.0 | 0.0 | 0.0 | 0.0 |
| `pose_grid_P0` | 99.7 | 2.4 | 2.4 | 25.0 | 25.0 |
| `accessories_P0` | 99.2 | 4.5 | 4.5 | 7.0 | 6.7 |
| `tilt_lamp_glasses_P0` | 97.4 | 75.4 | 75.4 | 67.5 | 67.4 |
| `tilt_lamp_noglasses_P0` | 99.5 | 84.0 | 83.6 | 71.7 | 71.3 |
| `tilt_nolamp_glasses_P0` | 96.9 | 99.0 | 95.9 | 80.5 | 77.8 |
| `tilt_nolamp_noglasses_P0` | 99.2 | 99.9 | 99.2 | 33.5 | 33.4 |
| `real_cardigan_P0` (weak) | 29.7 | 46.8 | 12.9 | 9.8 | 4.0 |
| `real_nocardigan_P0` | 0.4 | 6.2 | 0.0 | 38.6 | 0.2 |
| `swap_photo_P0` real (weak) | 41.9 | 14.5 | 5.2 | 15.7 | 6.9 |

**Attack units** (fake live share, %; events at 3 fps / 10 fps / every frame, cooldown 0).
| unit | shipped | `mn3` alone | shipped and `mn3` | facenox alone | shipped and facenox |
|---|---|---|---|---|---|
| `spoof_screen_fullframe_P0` | 53.9; 15 / 31 / 37 | 1.3; 0 | 0.7; 0 | 0.0; 0 | 0.0; 0 |
| `spoof_screen_P0` | 37.0; 0 | 0.0; 0 | 0.0; 0 | 0.0; 0 | 0.0; 0 |
| `spoof_photo_held_by_P0` | 0.0; 0 | 0.0; 0 | 0.0; 0 | 44.4; 0 | 0.0; 0 |
| `spoof_photo_P0` | 0.0; 0 | 0.0; 0 | 0.0; 0 | **72.2; 18 / 38 / 21** | 0.0; 0 |
| close replay, small photo, swap photo | 0.0 to 0.4; 0 | 0.0 to 0.4; 0 | 0.0 to 0.2; 0 | 0.0 to 1.0; 0 | 0.0; 0 |

With the surroundings replaced (E26 T1 `m` 0.5) the shipped cue gives 54 / 195 / 613 events on the full-frame replay
and 51 / 175 / 520 on the close replay; with either candidate added, 0 on both. LFW live share, `L43` / `P640`: shipped
91.1 / 84.5 %, `mn3` alone 97.7 / 97.7 %, combined 89.2 / 82.7 %; facenox alone 97.1 / 97.3 %, combined 89.4 / 82.6 %.

**Acceptance (D44).** Both pass (a), (b), (d) and (e), and both fail (c) by far: with `mn3`, 16 of the 18 real units
lose more than 2 points (`far_upright_P0` 100 to 9.9 %, every backlight clip to 0 %); with facenox, all 18. Neither is
a candidate to recommend; latency (f) is in log 7zx.

**Reading.** The candidates stop the replays because they reject this webcam, not because they see the replay: on
LFW web photos they pass 97 % of faces, on our clean, centred recordings often under 10 %. Both were trained on
CelebA-Spoof (mostly phone pictures), and our frames (640 by 480 webcam, compression, indoor light) are outside that.
facenox alone also passes 72 % of a photo on a phone (corrected 2026-12-17: not a printed photo) and would log it. A second cue would have to be trained or tuned on
webcam frames, which needs more people and attack devices than we have, so the survey ends here.

**E32b: threshold-free numbers** (added 2026-12-17, handoff 26, method D48 fixed before the analysis; stored E32
scores, private script `e32b_analysis.py`). Real = 22 532 frames of the 18 real units; replays = 1 831 frames of the
full-frame, close and screen replays (E33 windows); photos = 1 108 frames. AUC = chance that a real frame scores
above a replay frame.
| | `mn3` | facenox |
|---|---|---|
| frame-level AUC, real webcam against replay | **0.784** | **0.924** |
| frame-level AUC, real webcam against photo | 0.963 | 0.661 |
| clip-level AUC (unit means, 18 against 3) | 0.926 | 0.944 |
| LFW (`L43` and `P640`) against replay frames | 0.997 | 0.999 |
| LFW against our real webcam frames | 0.941 | 0.961 |
| median score: real webcam / replay / LFW `P640` | 0.102 / 0.0044 / 0.998 | -1.16 / -7.06 / 9.0 |
| best threshold on our clips (tuned on the test, information only) | 0.049: real 59.4 %, replay rejected 84.4 % | -4.54: real 82.3 %, replay rejected 86.1 % |

Both models score our real webcam frames far below LFW photos: the published threshold sits inside the real webcam
distribution, which looks like a domain shift or an offset, not only a weak cue. `mn3` separates real webcam faces from
replays less well than the rule asks (0.784 < 0.8). facenox separates them better (0.924) but not photos (0.661): a
threshold that keeps real faces lets most phone-photo frames through. Clip-level AUCs rest on 3 replay units. Even the
tuned threshold keeps only 82.3 % of real frames.

## 7zx. YuNet as the detector, and latency of the E32 candidates (E33, 2026-12-17)

Method in [D45](../decisions.md#d45-can-yunet-replace-the-detector-modes-e33-optional), fixed before the run (commit
`badb103`). YuNet `face_detection_yunet_2022mar.onnx` (OpenCV Zoo, MIT; the newer files need OpenCV 4.8 or later),
`cv2.FaceDetectorYN`, whole 640 by 480 frame, faces at score 0.6. Scripts `e33.py`, `e33_analysis.py` and
`lat_e32_e33.py` and the results stay in my private folder. i5-4570, CPU only; the run took one hour (log times
00:37:13 to 01:37:39), mostly the dlib encodings of the attack clips.

**(a) Detection under degradation** (frames with a face; the six E20 real clips, 0 to 20 s, every 3rd frame, 1 200
frames per level).
| level | YuNet | `small` (shipped) | `small_then_full` |
|---|---|---|---|
| base | 1199 (99.9 %) | 1068 (89.0 %) | 1200 (100 %) |
| dim1 | 1198 (99.8 %) | 772 (64.3 %) | 1200 (100 %) |
| gamma 1.6 | 1198 (99.8 %) | 850 (70.8 %) | 1200 (100 %) |
| warm | 1200 (100 %) | 620 (51.7 %) | 1150 (95.8 %) |

YuNet's misses are all in `backlight_P0` (2 of 200 frames at dim1 and at gamma 1.6, 1 at base).

**(b) Attack parts, whole pipeline with YuNet** (cooldown 0; events at 3 / 6 / 10 / 15 fps / every frame; first event
in brackets). The five clean parts (`spoof_screen_close_P0`, `spoof_photo_P0`, `spoof_screen_P0`, the `swap_photo_P0`
photo part, `spoof_photo_brightness_P0`) give 0 events at every rate. Full-frame replay:
| detector | events | first event s |
|---|---|---|
| `small` (shipped, log 7zb) | 15 / 27 / 31 / 57 / 37 | 12.67 / 11.67 / 11.60 / 11.60 / 11.53 |
| `small_then_full` (log 7zb) | 22 / 32 / 47 / 64 / 36 | 12.00 / 11.67 / 5.60 / 11.60 / 11.53 |
| YuNet | 27 / 59 / 68 / 108 / 157 | 13.67 / 13.33 / 13.30 / 13.33 / 13.27 |

The empty rooms give 7 and 37 detections at score 0.6 with YuNet (none with the shipped detector even at 0.3, log
7zb), and no event.

**(c) Latency** (per call, median over 300 calls after 20 warm-up calls, three runs; frames of `far_upright_P0` held
in memory; OpenCV 4.6 with 4 threads; a web browser was using about one core during the runs, so the machine was not
quiet).
| component | median ms, runs 1 / 2 / 3 | 95th percentile ms |
|---|---|---|
| shipped liveness, two models, one face | 23.50 / 24.17 / 24.75 | 56.7 to 63.0 |
| `anti-spoof-mn3`, one face (E32) | 7.89 / 7.87 / 7.63 | 9.1 to 10.6 |
| facenox, one face (E32) | 4.40 / 4.23 / 4.05 | 5.9 to 6.2 |
| detector `small` (shipped), 640 by 480 | 5.05 / 5.00 / 4.70 | 6.4 to 6.8 |
| detector `full`, 640 by 480 | 24.97 / 23.56 / 23.09 | 30.6 to 33.6 |
| YuNet 2022mar, 640 by 480 | 20.38 / 18.00 / 18.71 | 23.7 to 28.3 |

**(d) LFW `L43` recall** (the centre face at score 0.6): 13 232 of 13 233 (99.99 %).

**Outcome.** (b), (c) and (d) pass; (a) fails by 1 to 2 frames in 200 on one clip (99.8 against 100 % at dim1 and
gamma 1.6), so by the rule YuNet is not recommended. It is far ahead of the shipped `small` input (99.8 against 64.3 %
at dim1, 100 against 51.7 % at warm) and ahead of `small_then_full` at warm. It costs about 18 to 20 ms per frame
against 5 ms, only just inside the 20 ms limit, and with it the full-frame replay is logged later but more often
(27 against 15 events at 3 fps), because more of its frames carry a face.

## 7zy. Does the lead below the face replicate on LFW? (E34, 2026-12-17)

Method D46, fixed in commit `c440ae5` before any LFW pixel was measured for it (private scripts `e34.py`,
`e34_analysis.py`). Statistic: the E30 luminance spread in the lower sector of the band, on the stored E25 boxes.

**Feasibility.** LFW images are 250 by 250 and the face box is about 110 px wide, so the band (out to 1.0 box widths)
is about 330 px across. On `L43` (the central 250 by 188 crop) the whole band lies inside the frame for **0** images:
not testable. On `P640` it lies inside the frame for 12 241 images of 5 411 people, but the lower sector holds only
replicated copies of the image's bottom rows in all but 5 of them. That is what the liveness models see in that frame
type, but it is not a real torso.

**P640, rule of D46.**
| part | needed | measured | met |
|---|---|---|---|
| (i) live share, lowest minus highest decile of the spread | >= 15 points, non-increasing | 83.2 to 78.9 %, +4.2 points, not monotonic (88.2 % in decile 2; Spearman of the ten shares -0.66) | no |
| (ii) AUC for not live, grouped by person | >= 0.60 | 0.542 (folds 0.527 to 0.559) | no |
| (iii) added to the E25 model | top 5 and +0.01 | rank 14 of 18, AUC 0.723 to 0.723 (+0.001) | no |

**Secondary** (person level, threshold p < 0.0025): luminance spread rho -0.042 (p 0.0021), Sobel gradient -0.045
(p 0.00095) and colour distance to the face -0.073 (p 6e-8) pass the threshold; mean luminance and dark pixels do not.
With 5 411 people these are detectable but negligible effects (|rho| <= 0.07, against -0.66 in the clips).

**Answer** (corrected after review, handoff 27). The lead could not be tested on LFW; the lead stays a hypothesis; the lens clips are the test (D49). LFW has no real pixels below the face: on
`P640` the lower sector is copied edge pixels, so its numbers say nothing about a torso, and on `L43` no image has the
band inside the frame.

## 7zz. Several enrolment pictures against the tolerance (E35, 2026-12-17)

Method D47, fixed in commit `c440ae5` before the run (private scripts `e35_embed.py`, `e35_analysis.py`; 44 min of
embedding at 3 cores, i5-4570, CPU only). Genuine: P0 enrolled from k frames of `pose_grid_P0` (479 candidates over
60 s, one random frame per k-th of the clip, at least 1 s apart, 5 draws); clean test 4 228 frames of the other 17 real
units; degradation 27 E27 levels at 103 frames each. Strangers: 423 LFW people with at least 5 images, 415 with all 5
embedded (8 images without a face); 200 rosters of 10 and of 30; probes 6 113 cached images of the 5 716 LFW people
not on the roster. Frame level, single photos, no vote. Genuine: median over the 5 draws [range]; strangers: median
over rosters [2.5 to 97.5 percentile].

| k | tolerance | clean pass % | lowest unit % | degraded levels < 90 % (of 27) | false match per person, 10 enrolled | per person, 30 enrolled |
|---|---|---|---|---|---|---|
| shipped (1 still) | 0.6 | 98.7 | 91.3 (`backlight_P0`) | 5 | (k = 1 row) | (k = 1 row) |
| shipped (1 still) | 0.55 | 97.1 | 80.4 (`backlight_P0`) | 6 | | |
| shipped (1 still) | 0.5 | 93.6 | 65.8 (`backlight_P0`) | 7 | | |
| 1 | 0.6 | 99.5 [97.9 to 99.9] | 93.2 | 2 [1 to 7] | 5.2 [2.7 to 10.0] | 14.0 [9.8 to 17.8] |
| 1 | 0.55 | 94.2 [94.0 to 97.9] | 66.1 | 7 [6 to 9] | 0.8 [0.2 to 3.4] | 3.4 [1.3 to 5.5] |
| 1 | 0.5 | 68.4 [45.6 to 94.7] | 8.2 | 27 [7 to 27] | 0.1 [0.0 to 1.2] | 0.7 [0.1 to 2.0] |
| 3 | 0.6 | 99.5 [99.2 to 99.9] | 95.0 | 2 [0 to 5] | 10.6 [5.7 to 15.8] | 25.3 [20.9 to 30.2] |
| 3 | 0.55 | 98.7 [97.8 to 99.4] | 92.5 | 6 [3 to 7] | 2.1 [0.7 to 5.1] | 6.3 [3.5 to 8.7] |
| 3 | 0.5 | 96.8 [94.5 to 98.5] | 81.3 | 7 [7 to 9] | 0.3 [0.0 to 1.8] | 1.5 [0.3 to 2.9] |
| 5 | 0.6 | 100.0 [99.6 to 100.0] | 99.3 | 0 [0 to 1] | 13.6 [8.2 to 18.8] | 32.2 [26.8 to 37.1] |
| 5 | 0.55 | **99.9** [98.6 to 99.9] | **98.2** | **0** [0 to 4] | 2.9 [1.0 to 5.8] | **8.1** [5.0 to 10.9] |
| 5 | 0.5 | 98.8 [96.2 to 99.2] | 92.3 | 6 [4 to 8] | 0.4 [0.0 to 2.1] | 1.9 [0.5 to 3.4] |

Per photo the stranger shares are within 0.7 points of the per-person ones (private report). The k = 1 row at 0.6
reproduces D38 (14.0 against 13.7 % at 30 enrolled, a different pool).

**Reading.** At a fixed tolerance every extra picture adds look-alikes: at 0.6 and 30 enrolled the stranger share
rises from 14.0 to 25.3 and 32.2 %. Extra pictures also make the genuine side robust: with 5 pictures, 0.55 keeps
99.9 % of clean frames and no degraded level below 90 %, where one picture at 0.55 keeps 94.2 % with one unit at
66 %. A single enrolment picture at 0.5 depends on which frame is chosen (45.6 to 94.7 %).

**Rule of D47.** Acceptable: clean pass no more than 2 points below the shipped 98.7 %, no unit below 80 %, no more
than 5 degraded levels below 90 %. Acceptable cells: k = 1, 3 and 5 at 0.6, and k = 5 at 0.55. Lowest stranger share at
30 enrolled among them: **k = 5 at 0.55**, 8.1 % against 14.0 % for one picture at 0.6. Caveats: one genuine person,
pictures from one webcam session, strangers from LFW stills enrolled from LFW stills, frame level without the vote.

**E35b: a fairer stranger side** (added 2026-12-17, method D51 fixed in commit `f51645f` before the run; private
script `e36_analysis.py`). "Diverse" = the first k LFW photos of each roster person (as above); "similar" = the k of
the first 10 with the smallest mean pairwise distance, a same-session proxy (k = 1: the most typical photo). 152 of
415 pool people have 10 or more images. Genuine side as above (median over 5 draws).
| k | tol | clean pass % | lowest unit % | levels < 90 % | set | per photo @10 | per person @10 | per photo @30 | per person @30 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.6 | 99.5 | 93.2 | 2 | diverse / similar | 5.04 / 4.91 | 5.23 / 5.13 | 13.66 / 13.71 | 14.02 / 14.10 |
| 1 | 0.55 | 94.2 | 66.1 | 7 | diverse / similar | 0.74 / 0.84 | 0.77 / 0.87 | 3.30 / 3.62 | 3.40 / 3.73 |
| 1 | 0.5 | 68.4 | 8.2 | 27 | diverse / similar | 0.08 / 0.11 | 0.08 / 0.11 | 0.64 / 0.86 | 0.68 / 0.89 |
| 3 | 0.6 | 99.5 | 95.0 | 2 | diverse / similar | 10.21 / 8.81 | 10.56 / 9.07 | 24.81 / 21.94 | 25.34 / 22.51 |
| 3 | 0.55 | 98.7 | 92.5 | 6 | diverse / similar | 2.02 / 1.62 | 2.08 / 1.69 | 6.10 / 5.41 | 6.31 / 5.58 |
| 3 | 0.5 | 96.8 | 81.3 | 7 | diverse / similar | 0.28 / 0.22 | 0.27 / 0.23 | 1.38 / 1.29 | 1.45 / 1.34 |
| 5 | 0.6 | 100.0 | 99.3 | 0 | diverse / similar | 13.22 / 11.99 | 13.57 / 12.28 | 31.54 / 28.76 | 32.18 / 29.33 |
| 5 | 0.55 | 99.9 | 98.2 | 0 | diverse / similar | 2.76 / 2.36 | 2.88 / 2.47 | 7.96 / 7.18 | 8.14 / 7.45 |
| 5 | 0.5 | 98.8 | 92.3 | 6 | diverse / similar | 0.39 / 0.33 | 0.40 / 0.33 | 1.81 / 1.76 | 1.90 / 1.83 |

The proxy lowers the stranger share by at most 3 points at 0.6 and under 1 point at 0.55 for k = 3 and 5; for
k = 1 it is slightly higher (3.40 to 3.73 % at 0.55). The D47 rule picks k = 5 at
0.55 with both sets.

## 7zza. How to combine k enrolment pictures (E36, 2026-12-17)

Method D52, fixed in commit `f51645f` before the run (private script `e36_analysis.py`; curves in the private file
`e36_curves.txt`). Same data as E35 and E35b; 30 enrolled, stranger share per photo, median over 200 rosters; tolerance
= the largest value on a 0.005 grid at or below the target. Genuine: median over 5 draws [range of clean pass].
| rule | k | tol at 3 % (diverse / similar) | clean pass % at 3 % (diverse) | lowest unit % | levels < 90 % | tol at 1 % (diverse / similar) | clean pass % at 1 % (diverse) |
|---|---|---|---|---|---|---|---|
| minimum (shipped) | 1 | 0.545 / 0.540 | 93.7 [92.5 to 97.8] | 64.3 | 9 | 0.510 / 0.500 | 77.5 |
| minimum | 3 | 0.525 / 0.525 | 98.0 [96.5 to 99.0] | 88.1 | 6 | 0.490 / 0.490 | 96.3 |
| minimum | 5 | 0.515 / 0.515 | 99.3 [96.9 to 99.6] | 94.3 | 4 | 0.480 / 0.480 | 97.8 |
| mean of all | 3 | 0.560 / 0.555 | 97.8 [93.5 to 98.6] | 88.1 | 7 | 0.525 / 0.515 | 94.8 |
| mean of all | 5 | 0.565 / 0.560 | 98.2 [86.9 to 99.2] | 88.6 | 6 | 0.525 / 0.515 | 89.7 |
| mean of two smallest | 3 | 0.545 / 0.540 | 98.0 [96.9 to 98.7] | 88.6 | 7 | 0.505 / 0.500 | 94.6 |
| mean of two smallest | 5 | 0.530 / 0.530 | 99.3 [97.3 to 99.6] | 95.0 | 4 | 0.495 / 0.490 | 96.4 |
| centroid | 3 | 0.510 / 0.520 | 98.2 [96.8 to 99.6] | 88.1 | 6 | 0.475 / 0.480 | 96.9 |
| centroid | 5 | 0.500 / 0.510 | 99.6 [97.9 to 99.7] | 95.7 | 1 | 0.465 / 0.470 | 98.8 |

**Selection rule** (stranger share at most 4 % with both sets, the stricter tolerance; clean >= 98.7 %, at most 5
levels below 90 %, lowest unit >= 95 %):
| rule | k | tol | clean pass % | lowest unit % | levels < 90 % | passes |
|---|---|---|---|---|---|---|
| minimum | 1 | 0.550 | 94.2 | 66.1 | 7 | no |
| minimum | 3 | 0.535 | 98.3 | 90.4 | 6 | no |
| minimum | 5 | 0.525 | 99.5 | 96.8 | 3 | yes |
| mean of all | 3 / 5 | 0.565 / 0.570 | 98.2 / 98.4 | 89.0 / 90.4 | 6 / 6 | no |
| mean of two smallest | 3 | 0.550 | 98.3 | 90.0 | 6 | no |
| mean of two smallest | 5 | 0.540 | 99.5 | 95.9 | 2 | yes |
| centroid | 3 | 0.515 | 98.4 | 90.4 | 6 | no |
| centroid | 5 | 0.510 | **99.7** | **97.1** | **1** | yes |

**Answer.** Five pictures are needed; then the minimum, the mean of the two smallest and the centroid all pass, and
the centroid is selected by the fixed tie-break, with a lead over the minimum that is within the spread over draws.
One genuine person, LFW strangers, frame level without the vote; the second person comes with the friend clips.

## 7zzb. Is a screen-replay veto from facenox feasible in-sample? (E37, 2026-12-17)

Method D53, fixed in commit `f51645f` before the run (private scripts `e37.py`, `e37_analysis.py`). Stored shipped
results and stored E32 facenox scores; the veto sets the largest face's liveness to 0 when facenox < tau. In-sample:
tau is judged on the same clips it is chosen on.

**Operating points of facenox alone** (frames): at 99 / 95 / 90 % of real webcam frames passing (tau -7.63 / -6.34 /
-5.51), it rejects 59.0 / 79.9 / 89.8 % of full-frame replay frames and 22.7 / 55.1 / 73.2 % of close replay frames.

**Veto on the shipped liveness** (13 real units at 90 % live or more at base; other attacks: close, phone photo,
screen, swap photo, bright phone photo, all 0 events at base):
| tau | worst loss on the 13 units (points) | full-frame events 3 / 6 / 10 / 15 fps / every | other attacks | feasible |
|---|---|---|---|---|
| shipped | 0 | 15 / 27 / 31 / 57 / 37 | 0 | n/a |
| -10.0 | 0.0 | 8 / 10 / 14 / 10 / 27 | 0 | no (every frame) |
| -9.5 | 0.2 | 6 / 5 / 11 / 7 / 15 | 0 | yes |
| -9.0 | 0.6 | 5 / 3 / 4 / 6 / 0 | 0 | yes |
| -8.5 | 1.0 | 5 / 3 / 0 / 0 / 0 | 0 | yes |
| -8.25 | 1.6 | 5 / 2 / 0 / 0 / 0 | 0 | yes |
| -8.0 | 2.3 (`tilt_backlight_P0`) | 5 / 0 / 0 / 0 / 0 | 0 | no |
| -7.0 | 11.3 (`far_upright_3_backlight_P0`) | 0 / 0 / 0 / 0 / 0 | 0 | no |
| -5.0 | 64.4 (`tilt_backlight_P0`) | 0 | 0 | no |

The weak real units (`sweep_dim`, `sweep_tilt`, the cardigan clips, the swap photo's real part) do not move at
tau -9.5: they are already rarely live. **Answer.** Feasible in-sample for tau -9.5 to -8.25: the two models' errors
are complementary on these clips. The window sits in the extreme tail of real webcam scores and was found on the one
full-frame clip, so it needs hold-out clips (D53) before anything is claimed.

## 7zzc. The lens clips: clothing and chair position changed one at a time (2026-12-17)

Method D55, fixed in commit `f0a150f` before any lens clip was evaluated; predictions D49 (commit `c440ae5`). Three
new real recordings of P0, 640 by 480, 30 fps, 15.03 s each (private scripts `lens_run.sh`, `lens_eval.py`, `e38.py`).
Per-model scores were computed with the same models and boxes in the pixel pass instead of `eval_clip models` (no crop
images written); the numbers are the same quantity.

**Setup controls.**
| clip | `small`: frames with a face | full: frames with a face | box width (full) | box centre x, y (full) | frame luma | face luma |
|---|---|---|---|---|---|---|
| `lens_black_weak_P0` | **0.0 %** | 100.0 % | 205 px | 424, 188 | 117.7 | 68.5 |
| `lens_teal_weak_P0` | 98.9 % | 100.0 % | 205 px | 434, 191 | 123.7 | 71.1 |
| `lens_black_centred_P0` | 75.6 % | 100.0 % | 207 px | 343, 190 | 129.0 | 77.4 |

`small` finds no face in the black-weak clip (as in the original weak set-up, log 7za), so by the rule fixed in D55 the
primary measure for all three clips uses the full-size detector. Black-weak and teal differ by 10 px and 3 px in box
centre and 0 px in width (10 % of the width = 20.5 px): **L1 is not confounded by position or size.**

**Primary: live share, full-size detector** (largest face, 85 px or wider, all frames).
| clip | live % | 0 to 5 s | 5 to 10 s | 10 s to end | `2.7 V2` alone | `4 V1SE` alone |
|---|---|---|---|---|---|---|
| `lens_black_weak_P0` | 2.7 | 3.3 | 1.3 | 3.3 | 25.9 | 1.1 |
| `lens_teal_weak_P0` | **63.9** | 92.0 | 64.0 | 35.8 | 16.4 | 94.7 |
| `lens_black_centred_P0` | 0.0 | 0.0 | 0.0 | 0.0 | 32.2 | 0.0 |

With `small`: teal 70.6 % (84.4 / 68.0 / 59.7), centred 3.2 % (7.1 / 1.8 / 0.8), black-weak no face.

**Rules of D49 and D55.**
- **L1 holds:** teal is 61.2 points above black-weak and above it in 3 of 3 thirds. The clothing below the face matters.
- **L2 does not hold:** centred is 2.7 points below black-weak, above it in 0 of 3 thirds. Moving the chair to the
  centre and removing the bag did not help.
- The change is carried by the `4 V1SE` model (1.1 to 94.7 %); `2.7 V2` barely moves (25.9 to 16.4 %).

**The vote** (shipped settings; events of P0; cooldown 0 in brackets), 3 fps / 10 fps / every frame:
| clip | full-size detector | `small` (shipped) |
|---|---|---|
| `lens_black_weak_P0` | 0 / 0 / 0 | no face |
| `lens_teal_weak_P0` | logged at 1.67 s / 1.50 s / not logged (13 / 10 / 0) | 0 / 0 / 0 |
| `lens_black_centred_P0` | 0 / 0 / 0 | 0 / 0 / 0 |

**With the shipped detector P0 is not logged on any of the three clips.** On teal the frames are live (70.6 %) but
their liveness sits just above 0.5 (median 0.56; mean 0.61 over live frames), and the vote needs a streak mean of 0.6.
Match distance is never the problem: median 0.289 to 0.347, 95th percentile at most 0.368, no frame at 0.55 or more.
The practical result is therefore stronger than the live shares (added after review, handoff 29): with the shipped
detector and vote a real, enrolled person was never logged in this spot, whatever the top.

**Did the person move on the teal clip?** (added after review, handoff 29; full-size boxes; pose from dlib landmarks and
`solvePnP` as in E25, every 3rd frame; private script `teal_thirds.py`)
| third | live % | face width median | face luma median | yaw median | pitch median | box centre x, y |
|---|---|---|---|---|---|---|
| 0 to 5 s | 92.0 | 207 px | 70.8 | +4.5 | -4.5 | 428, 192 |
| 5 to 10 s | 64.0 | 204 px | 71.5 | +2.8 | -3.9 | 436, 190 |
| 10 s to end | 35.8 | 205 px | 71.1 | +2.6 | -3.5 | 436, 192 |

Size, face brightness and pose hardly change (2 degrees of yaw, 8 px to the side), so the fall from 92 to 36 % is not
explained by the person moving closer, turning or the light changing. The black clips stay at 1 to 3 % in every third
with similar small pose changes.

**The lead and the ablations** (full-size boxes; every 5th frame for the spread, every 3rd for the ablations).
| clip | lower-sector luminance sd (median) | live % at T0, same frames | B-bottom replaced | T1 `m` 0.5 |
|---|---|---|---|---|
| `lens_black_weak_P0` | 27.2 | 2.0 | **100.0** | 100.0 |
| `lens_teal_weak_P0` | 10.3 | 67.5 | 100.0 | 100.0 |
| `lens_black_centred_P0` | 25.3 | 0.0 | **100.0** | 100.0 |

The D49 ranking (the clip with the lowest live share has the highest spread) is not met strictly: centred has the
lowest live share but the second-highest spread (25.3 against 27.2). The two black clips have about 2.5 times teal's
spread, so the direction agrees, but spread and clothing change together here, and three clips cannot separate them.
Replacing only the region below the face (B-bottom) lifts both black clips from 0 to 2 % to 100 %, as on the old weak
clips (E30). **Caution (added after review, handoff 29):** replacing pixels by replicated edges also gave 100 % on the
close screen replay in E26, so this shows that the models are sensitive to that region, not that clothing is the cue.
The clothing result rests on L1 alone; E39 changes only the brightness, edges and texture below the face (log 7zzh).

**facenox, real-side hold-out for D53** (tau frozen at -8.5): 0.0 % of frames below tau on all three clips (medians
-2.07, -2.20, -1.82). Recorded, nothing adopted.

## 7zzd. Five enrolment pictures from five seconds (E38, 2026-12-17)

Method D56, fixed in commit `f0a150f` before the run. 5 frames at least 1 s apart from a 5 s window, stored E35
embeddings with exactly one face; 5 draws per window (the draws differ only in the first frame, because the 1 s
spacing then fixes the rest). Test: the 17 clean units minus the window's own unit; degradation levels only for
windows not from the two degradation clips. Median over draws.
| window | min k = 1, 0.550 | min k = 5, 0.525 | centroid k = 5, 0.510 |
|---|---|---|---|
| `far_upright_P0` 0 to 5 s | 97.5 / 88.6 / n.j. | 98.3 / 89.8 / n.j. | 97.0 / 84.0 / n.j. |
| `sweep_lossless` 0 to 5 s | 97.5 / 85.4 / n.j. | 98.1 / 86.3 / n.j. | 96.8 / 79.5 / n.j. |
| `tilt_nolamp_glasses_P0` 0 to 5 s | 96.8 / 84.0 / 8 | 97.5 / 86.8 / 7 | 96.3 / 84.0 / 9 |
| `pose_grid_P0` 0 to 5 s | 96.0 / 78.5 / 7 | 97.1 / 82.6 / 7 | 94.9 / 74.9 / 7 |
| `pose_grid_P0` 30 to 35 s | 94.2 / 70.1 / 9 | 94.8 / 76.5 / 9 | 91.2 / 51.7 / 11 |
| `pose_grid_P0` 45 to 50 s | 99.4 / 92.5 / 3 | 99.4 / 94.6 / 2 | 97.6 / 89.6 / 5 |

Cells: clean pass % / lowest unit % / degraded levels below 90 % (n.j. = not judged, the window comes from a
degradation clip). `tilt_lamp_noglasses_P0` 0 to 5 s and `pose_grid_P0` 15 to 20 s gave no valid draw (too few frames
with exactly one face). The lowest unit is mostly `backlight_P0` or `tilt_backlight_P0`. Results at the 3 % tolerances
are in the private report; they are lower still.

**Answer.** The D52 selection rule (clean at least 98.7 %, lowest unit at least 95 %, at most 5 levels below 90 %)
**fails in every window for every rule**. Five pictures from 5 s add 0.5 to 1 point over one picture; the centroid is
worse than the minimum when the pictures are alike. Even windows with head turns (`pose_grid_P0`) fail; the best
(45 to 50 s) misses only the lowest unit (94.6 %). The benefit seen in E35 and E36 came from pictures spread over
60 s of different poses, not from the number five.

## 8. Problems seen

- `ros2 node list` and rqt_graph empty at first: ROS daemon cache; fixed with `ros2 daemon stop` / `start`.
- Service paths are `/face_attendance/enroll_face` and `/face_attendance/get_attendance` (not under the node names).
- rqt shows amdgpu / radeonsi errors in Docker: no GPU access, falls back to CPU rendering (harmless).
- v4l2_camera "Failed opening device /dev/video10": container was started without `--device /dev/video10`.
  Devices can't be added to a running container; restart it with the flag.
- v4l2_camera "Failed mapping device memory" / "Current pixel format: @ 0x0": nothing was writing into
  /dev/video10 (Part C stopped). Order must be: Windows stream, then Part C, then launch.
- New terminals get "permission denied" on the Docker socket until the user logs out and back in after
  `usermod -aG docker` (`newgrp docker` only fixes the current terminal).
- Stray processes (an old replay writing to /dev/video10, a second launch) slowed or corrupted runs;
  `scripts/check_clean.sh` and `docs/running-tests.md` were added for this.

## 7zze. Five alike pictures against today's enrolment in the same window (E38b, 2026-12-17)

Method D57, fixed in commit `b5ed1bb` (21:31) before the run; the E38 draws, test units and levels unchanged (private
script `e38b.py`, about 1 minute of CPU, i5-4570, CPU only; the E38 rows reproduce exactly). Reference: today's
enrolment, one picture at 0.6 (the first frame of each draw). Median over 5 draws.

| window | min k5 0.525: clean / shipped / diff | lowest unit: rule / shipped / diff | levels below 90 %: rule / shipped | D57 rule |
|---|---|---|---|---|
| `far_upright_P0` 0 s | 98.3 / 99.0 / -0.6 | 89.8 / 91.8 / -2.0 | left out | pass |
| `sweep_lossless` 0 s | 98.1 / 99.2 / -1.1 | 86.3 / 93.6 / **-7.3** | left out | fail |
| `tilt_nolamp_glasses_P0` 0 s | 97.5 / 98.6 / -1.1 | 86.8 / 91.8 / **-5.1** | 7 / 6 | fail |
| `pose_grid_P0` 0 s | 97.1 / 98.4 / -1.3 | 82.6 / 90.9 / **-8.2** | 7 / 6 | fail |
| `pose_grid_P0` 30 s | 94.8 / 97.9 / **-3.1** | 76.5 / 88.6 / **-12.1** | **9** / 6 | fail |
| `pose_grid_P0` 45 s | 99.4 / 99.6 / -0.2 | 94.6 / 94.3 / +0.4 | 2 / 2 | pass |

Two windows have no valid draw (as in E38). The paired per-draw differences of clean pass are negative in every draw except one in `far_upright_P0`
and one in `pose_grid_P0` 45 s. The centroid at 0.510 fails in all 6 windows (lowest unit 4.6 to 36.9 points below).
**Five alike pictures at 0.525 are worse on genuine frames than one picture at 0.6; D56 stands.** The lowest unit is
almost always a backlight recording.

## 7zzf. P1, the second person: enrolment, genuine side, cross test and enrolment sources (2026-12-17)

Method D58, fixed in commit `b5ed1bb` before any P1 clip was run. P1 agreed to the recordings; clips, frames, embedding
and the private face sets stay outside git (private scripts `friend_eval.sh`, `friend_inner.sh`, `embed_units.py`,
`p1_eval.py`, `impostor_time.py`, run by `friend_all.sh`). Code `main` at 8076c03. Clips by `ffprobe`: 640 by 480,
30 fps; `enroll_P1` 5.03 s, `far_upright_P1` 60.03 s, `walk_in_P1` 40.0 s. The A clips do not exist; the E35/E36
stranger step and the D54 check were skipped and said so. CPU for the P1 and dark runs, the P0 unit embeddings and the
reports: about 75 min (i5-4570, CPU only).

**Enrolment** (shipped procedure: first frame at or after 2.5 s with exactly one face from `small`): frame at 2.50 s,
face 200 px wide. P0 was already within the tolerance of this picture (distance 0.599); the real service adds a warning
in that case. Taking any other single frame of `enroll_P1` gives 95.4 to 98.5 % pooled recognition at 0.6 (median
96.3 %, the service frame 96.3 %).

**Genuine side** (set P0 plus P1; `small`; live share at 85 px or wider; cooldown-0 events of P1 at 3 / 10 fps / every
frame; `small_then_full` differs only in `walk_in_P1` 12 to 30 s).
| clip, segment | face % | width | live % | live % 2.7 V2 / 4 V1SE | recognised % at 0.6 / 0.55 / 0.5 | distance median / p95 | events |
|---|---|---|---|---|---|---|---|
| `enroll_P1` | 100.0 | 201 | 100.0 | 96.7 / 100.0 | 100 / 100 / 100 | 0.193 / 0.273 | 11 / 36 / 106 |
| `far_upright_P1` 0 to 10 s | 100.0 | 182 | 97.3 | 93.3 / 99.7 | 100 / 100 / 100 | 0.308 / 0.385 | 25 / 81 / 243 |
| 10 to 20 s | 100.0 | 119 | 99.0 | 88.3 / 100.0 | 100 / 100 / 100 | 0.355 / 0.434 | 24 / 84 / 245 |
| 20 to 30 s | 100.0 | 89 | 100.0 | 94.3 / 100.0 | 98.0 / 95.7 / 89.0 | 0.404 / 0.548 | 19 / 84 / 245 |
| 30 to 40 s | 100.0 | 73 | 100.0 | 58.8 / 100.0 | 100 / 100 / 98.3 | 0.401 / 0.467 | 3 / 4 / 17 |
| 40 to 50 s | 100.0 | 58 | no verdict | | 100 / 100 / 98.7 | 0.410 / 0.473 | 0 / 0 / 0 |
| 50 s to end | 100.0 | 52 | no verdict | | 100 / 99.7 / 96.3 | 0.425 / 0.494 | 0 / 0 / 0 |
| `walk_in_P1` 4 to 12 s | 100.0 | 139 | 86.2 | 21.7 / 95.4 | 100 / 100 / 100 | 0.252 / 0.295 | 10 / 3 / 0 |
| 12 to 30 s (looking around) | 75.6 | 137 | 80.1 | 23.5 / 99.3 | 76.5 / 69.1 / 61.8 | 0.380 / 0.667 | 2 / 32 / 28 |
| 30 to 36 s | 100.0 | 106 | 100.0 | 54.4 / 100.0 | 100 / 100 / 100 | 0.391 / 0.461 | 17 / 60 / 180 |
| 36 s to end | 100.0 | 148 | 89.3 | 61.6 / 81.2 | 100 / 100 / 100 | 0.373 / 0.413 | 6 / 19 / 53 |

Vote with shipped settings: P1 is logged on every clip at every rate: `enroll_P1` 1.67 / 1.50 / 1.50 s,
`far_upright_P1` 1.67 / 1.90 / 1.90 s, `walk_in_P1` 1.33 / 1.80 / 12.03 s after he enters (4 s). No other name is
logged. By face width in `far_upright_P1`: recognised 97.5 to 100 % in every bin down to under 70 px; live 96.9 to 100 %
from 85 px up; below 85 px (reached between 30 and 40 s) liveness gives no verdict, so a person who sits that far back is not logged.

**Cross test** (D38 part 3; cooldown 0; false-name events at 3 / 10 fps / every frame; frames with the false name;
smallest distance). P1 clips against P0 alone (today's roster):
| clip | 0.6 | 0.55 | 0.5 |
|---|---|---|---|
| `enroll_P1` | **3 / 10 / 28**, 66 of 151 frames | 0 / 0 / 0, 0 frames | 0, 0 frames |
| `far_upright_P1` | **22 / 71 / 240**, 359 of 1 801 | 0 / 0 / 0, 5 frames | 0, 0 frames |
| `walk_in_P1` | 0 / 0 / 0, 99 of 1 192 | 0, 0 frames | 0, 0 frames |

Smallest distance of a P1 frame to P0: 0.544. P0 against P1 alone, every frame on the stored boxes and liveness (all 18
units had a sampled frame within 0.7 of P1, so all were embedded on every frame, as D58 fixed):
| tolerance | units in which P0 is logged as P1 (shipped cooldown) | false-name events, 18 units, 3 / 10 fps / every frame | smallest distance |
|---|---|---|---|
| 0.6 | **14 of 18** | 685 / 2 639 / 8 000 | 0.463 |
| 0.55 | **9 of 18** | 78 / 383 / 1 326 | |
| 0.5 | 0 of 18 | 0 / 0 / 0 | |

The four units without a false log at 0.6 are the weak recordings, where the real person is rarely judged live
(`sweep_tilt`, `real_cardigan_P0`, `real_nocardigan_P0`, the real part of `swap_photo_P0`); 45 to 100 % of their frames
are still named P1. Lens clips against P1: the teal clip with full-size boxes logs P1 at 0.6 (10 / 9 / 0); `real_dark_P0` with
`small_then_full` gives 0 / 20 / 78 at 0.6 and nothing at 0.55. **Both enrolled** (largest face, 0.6): of 4 707 sampled
P0 unit frames, 1 353 lens frames and 402 dark frames none is named P1; of 2 910 P1 frames 3 are named P0 and 101 unknown.
Streak level (handoff 25, evidence only): the 268 stranger streaks at every frame (P1 against P0) have mean distances
0.577 to 0.589; genuine streaks have a 5th percentile of 0.263 and a median of 0.347 (the share of genuine streaks above
0.57 is not in the output). No new parameter.

**Enrolment sources for P1 (E39a)** (test: largest face, `small`, `far_upright_P1` and `walk_in_P1` from 4 s, by
segment; median over 5 draws; pooled pass / lowest segment):
| source | rule | result | single service frame on the same test frames |
|---|---|---|---|
| (b) `enroll_P1`, 5 frames 1 s apart | minimum k1 0.6 | 96.4 / 77.2 | 96.3 / 76.5 |
| | minimum k5 0.525 | 94.8 / 69.4 | |
| | centroid k5 0.510 | 94.2 / 66.7 | |
| (c) `walk_in_P1` 12 to 30 s, 5 frames 3 s apart | minimum k1 0.6 | 92.8 [8.9 to 99.9] / 81.7 | 99.7 / 98.0 |
| | minimum k5 0.525 | **100.0 / 99.7** | |
| | centroid k5 0.510 | 100.0 / 100.0 | |

On a second person, 5 alike pictures from 5 s are again worse than one; 5 pictures spread over 18 s of looking around
are better than the single service frame and far more stable than one random frame from the same window. The lowest
segment in (b) is always `walk_in_P1` 12 to 30 s (he looks around). Two clips; numbers only.

**P1 as new real units** (E28 / E25 / E30 definitions; not in the old rank statistic; the user describes the top and
light to the reviewer):
| unit | frame luma | face luma | ring | face minus ring | lower-sector sd | live % |
|---|---|---|---|---|---|---|
| `enroll_P1` | 127.7 | 44.0 | 90.3 | -46.3 | 10.4 | 100.0 |
| `far_upright_P1` 0 to 10 s | 133.1 | 60.4 | 67.5 | -7.1 | 8.4 | 97.3 |
| `far_upright_P1` whole | 133.5 | 60.1 | 63.0 | -6.0 | 24.8 | 98.7 |
| `walk_in_P1` from 4 s | 136.1 | 42.6 | 50.4 | -8.3 | 32.6 | 86.6 |

**facenox real-side hold-out** (tau -8.5): share of frames below tau 0.0 % (`enroll_P1`, `far_upright_P1`,
`real_dark_P0`) and 0.1 % (`walk_in_P1`). **D54 interim:** spread enrolment (c) meets the P1 bar, 5 s enrolment (b)
does not; A not available, undecided.

## 7zzg. The two dark clips: a real close screen replay in a dark room (2026-12-17)

Method D60, fixed in commit `b5ed1bb` before either clip was evaluated; decision table of handoff 21. Clips by
`ffprobe`: 640 by 480, 30 fps; `real_dark_P0` 40.0 s (402 frames decoded), `spoof_screen_close_dark_P0` 50.03 s (1 501
frames), fake from 3 s. Set: P0's shipped enrolment. Private scripts `dark_eval.py`, `friend_post.py`.

| clip, detector | frame luma | face luma | face found | live % (2.7 V2 / 4 V1SE) | recognised at 0.6 | logged, shipped: 3 / 10 fps / every frame | cooldown 0 events |
|---|---|---|---|---|---|---|---|
| `real_dark_P0`, `small` | 34.1 | 35.6 | 18.9 % | 100.0 (100.0 / 98.7) | 100 % | no / 4.30 s / 4.03 s | 0 / 6 / 43 |
| `real_dark_P0`, `small_then_full` | 34.1 | 32.4 | 100.0 % | 100.0 (100.0 / 99.5) | 100 % | 1.67 / 1.50 / 1.50 s | 36 / 119 / 357 |
| attack from 3 s, `small` | 110.3 | 74.9 | 84.9 % | **17.4** (41.4 / 10.8) | 99.9 % | **10.67 / 10.40 / 10.40 s** | **3 / 15 / 38** |
| attack from 3 s, `small_then_full` | 110.3 | 76.8 | 100.0 % | **15.5** (37.1 / 9.3) | 99.9 % | **10.67 / 10.40 / 10.40 s** | **3 / 15 / 38** |

**Outcome B: the real close iPad replay logs P0 in a dark room, in both detector modes.** The simulation (gamma 2.2: 1 /
0 / 0 / 0 / 0 at 3 / 6 / 10 / 15 fps / every frame; gamma 3.0: 1 / 8 / 14 / 22 / 41; T4 x0.5: 3 / 3 / 9 at 3 / 10 fps /
every frame) predicted the hole; the real counts (3 / 7 / 15 / 18 / 38) lie between gamma 2.2 and 3.0. The mechanism
differs: the room is dark (frame luma 34 without the screen) but the screen lights its own face to grey 75 to 77, while
the real face in the dark room is at 32 to 36. `real_dark_P0` is darker than 70, so it tests the hazard.

| vote profile | attack: logged / cooldown-0 events (3 / 10 fps / every frame) | `real_dark_P0` logged, `small` / `small_then_full` |
|---|---|---|
| shipped | yes / 3 / 15 / 38 | no, 4.30, 4.03 s / 1.67, 1.50, 1.50 s |
| strict profile (D31) | at every frame only (21.6 s) / 0 / 0 / 3 | 6.33, 3.50, 2.23 s / 1.00 s at every rate |
| `min_mean_liveness` 0.85 | no / 0 / 0 / 0 | no, 4.30, 4.03 s / 1.67, 1.50, 1.50 s |

E21 `L_min` with the dark clips added: no floor on face grey can work, since the attack faces (p10 61, median 75) are
brighter than the real dark faces (median 32 to 36). No face of 85 px or more is below the stored `L_min` or `S_min` in
either clip. C0 with `real_dark_P0` as the real target (shipped, every 3rd frame: detection 15.7 %, live 100 %) matches
F1 dim1 (25.5 %, 100 %) within 10 points; the E20 F1 numbers gain weight.

## 7zzh. Colour or boundary below the face (E39, synthetic, 2026-12-17)

Method D59, fixed in commit `b5ed1bb` before the run. Only the region below the face changes (x within 1.2 box widths
of the centre, from 0.1 box heights under the box to the frame bottom, feathered over 5 % of the box width); face and
everything else stay original. Lens clips: full-size boxes, every 3rd frame, 151 frames each. Attack clips: stored
`small` boxes, every frame of the fake parts (as E30), events with cooldown 0. Private script `e39.py`, about 60 min of
CPU (i5-4570, CPU only). Control x1.0: largest liveness difference against the stored run 5e-7; stored live shares and
attack events reproduced.

**Real clips** (live share, mean of the two models at least 0.5; per model `2.7 V2` / `4 V1SE`):
| variant | `lens_teal_weak_P0` | `lens_black_weak_P0` | `lens_black_centred_P0` |
|---|---|---|---|
| x1.0 (control) | 67.5 (17.2 / 94.7) | 2.0 (23.8 / 0.7) | 0.0 (30.5 / 0.0) |
| x0.75 | 77.5 | | |
| x0.5 | 97.4 | | |
| x0.35 | 92.1 (35.1 / 98.7) | | |
| x1.5 | | 28.5 | 15.9 |
| x2.5 | | 93.4 (96.7 / 66.9) | 77.5 (96.7 / 20.5) |
| F (flat mean colour) | 100.0 | **100.0** (100.0 / 97.4) | **98.7** (100.0 / 2.0) |
| G (blur, sigma 0.2 w) | 100.0 | **100.0** (100.0 / 97.4) | **100.0** (100.0 / 15.9) |

Pre-registered readings: **H-dark does not hold** (teal at x0.35 gains 24.6 points instead of losing 30). **H-edge
holds** (F and G lift both black clips by 98.0 to 100 points with the mean brightness unchanged). On the centred clip
the lift comes from `2.7 V2`; `4 V1SE` stays low (2.0 and 15.9 %).

**Attack clips** (events with cooldown 0 at 3 fps / 10 fps / every frame):
| variant | `spoof_screen_close_P0` | `spoof_screen_fullframe_P0` | `spoof_photo_P0` |
|---|---|---|---|
| x1.0 (control) | 0 / 0 / 0 | 15 / 31 / 37 | 0 / 0 / 0 |
| x0.75 | 0 / 0 / 0 | **18 / 57 / 126** | 0 / 0 / 0 |
| x0.5 | 0 / 0 / 0 | **18 / 36 / 107** | 0 / 0 / 0 |
| x0.35 | 0 / 0 / 0 | **17 / 33 / 78** | 0 / 0 / 0 |
| x1.5 | 0 / 0 / 0 | 0 / 4 / 0 | 0 / 0 / 0 |
| x2.5 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| F | 0 / 0 / 0 | **28 / 56 / 187** | 0 / 0 / 0 |
| G | 0 / 0 / 0 | **23 / 68 / 224** | 0 / 0 / 0 |

F and G raise the black clips and add full-frame replay events: **a hole, not a fix.** The region below the face
influences both models' verdicts in both directions; flattening it makes real and replayed faces look live alike.
Brightening it (x1.5, x2.5) lifts the black clips and lowers the full-frame replay in this synthetic test; with H-dark
failed on the teal clip, that is recorded and not turned into advice.

## 7zzi. Vote profile and detector input: the price list (E43, 2026-12-18)

Method D62, fixed in commit `c21ce6a` before any run. `small_then_full` runs are the stored `small` runs with a full-frame
pass on the frames where `small` finds no box at 0.6 (shipped `FrameEvaluator`, about 6 700 frames, about 15 min on 3
cores, i5-4570, CPU only); stored full-mode runs for the lens clips and the two cardigan clips. Check: on `enroll_P1`,
`far_upright_P1`, `walk_in_P1`, `real_dark_P0` and `spoof_screen_close_dark_P0` the rebuild matches the real
`small_then_full` runs of main face for face (box, score, liveness; embedding difference 0). Private scripts
`h30_fill.py`, `h30_e43.py`.

**Attack clips** (fake parts; events with cooldown 0 at 3 / 6 / 10 / 15 fps / every frame). The other five attack clips
give 0 in every cell.
| cell | `spoof_screen_fullframe_P0` | `spoof_screen_close_dark_P0` |
|---|---|---|
| `small`, shipped | 15/27/31/57/37 | 3/7/15/18/38 |
| `small`, `min_mean_liveness` 0.85 | 0/0/0/0/0 | 0/0/0/0/0 |
| `small`, strict (D31) | 0/1/0/0/0 | 0/0/0/1/3 |
| `small_then_full`, shipped | 22/32/47/64/36 | 3/7/15/18/38 |
| `small_then_full`, 0.85 | 0/0/0/0/0 | 0/0/0/0/0 |
| `small_then_full`, strict | 0/1/0/0/0 | 0/0/0/1/3 |

**Price list** (shipped cooldown, first event in s at 3 / 10 fps; - = not logged; only units that change):
| unit | `small` shipped | `small` 0.85 | `small` strict | `small_then_full` shipped | `small_then_full` 0.85 | `small_then_full` strict |
|---|---|---|---|---|---|---|
| `walk_in_P1` | 5.33 / 5.80 | - / - | - / - | 5.33 / 5.80 | - / - | - / - |
| `enroll_P1` | 1.67 / 1.50 | 2.67 / - | 2.67 / - | 1.67 / 1.50 | 2.67 / - | 2.67 / - |
| `far_upright_P1` | 1.67 / 1.90 | 17.00 / 15.50 | 17.00 / 15.50 | 1.67 / 1.90 | 17.00 / 15.50 | 17.00 / 15.50 |
| `tilt_lamp_glasses_P0` | 4.67 / 2.30 | 21.67 / 15.70 | 2.33 / 15.70 | 2.67 / 2.20 | 13.67 / 15.70 | 13.67 / 15.70 |
| `far_upright_2_P0` | 1.67 / 1.50 | - / - | 1.00 / 1.00 | 1.67 / 1.50 | - / - | 1.00 / 1.00 |
| `sweep_dim` | 6.33 / 5.50 | - / 5.50 | 2.33 / 2.00 | 2.33 / 1.80 | 2.33 / 1.80 | 1.67 / 1.30 |
| `accessories_P0` | 3.33 / 2.40 | 3.33 / 2.40 | 2.67 / 1.90 | 1.67 / 1.50 | 1.67 / 1.50 | 1.00 / 1.00 |
| `real_dark_P0` | - / 4.30 | - / 4.30 | 6.33 / 3.50 | 1.67 / 1.50 | 1.67 / 1.50 | 1.00 / 1.00 |

Never logged in any cell: `sweep_tilt`, `real_cardigan_P0`, `real_nocardigan_P0`, `swap_photo_P0` real part, and the
three lens clips. Rule D62: no cell passes. `small_then_full` shipped fails (i) on the full-frame replay; every 0.85 or
strict cell fails (ii) and (iii) on the P1 clips.

**Margins** (judged streaks = streaks of the unit's own name that reach the frame count and the duration; share whose
mean liveness is within 0.05 of the line; fragile above 25 % at 3, 10 fps or every frame): shipped vote, either detector:
4 of 19 or 20 logging units fragile (`sweep_lossless` 50 to 75 %, `sweep_stream` 50 to 67 %, `tilt_lamp_glasses_P0` 33 %,
`walk_in_P1` 20 to 33 %, 60 % at 4.8 fps); with 0.85: 7 to 8 of 17 (`enroll_P1` and `far_upright_P1` up to 100 %).

## 7zzj. Look-alike pair or domain effect? (E40 and D73, 2026-12-18)

Method D63 and D73, fixed in commit `c21ce6a` before any run. Stored embeddings only. Private script `h30_e40.py`.

**(a) Enrolment picture of P1** (P0's 18 units, every frame, against a set holding only that picture; units logged as P1
with the shipped cooldown at 3 / 10 fps / every frame):
| P1 picture (pooled genuine pass) | 0.6 | 0.55 | 0.5 |
|---|---|---|---|
| lowest (3.57 s, 95.4 %) | 14/14/14 | 5/8/10 | 0/0/1 |
| median (4.53 s, 96.3 %) | 14/14/14 | 9/12/13 | 0/1/4 |
| highest (2.20 s, 98.5 %) | 13/14/14 | 0/4/7 | 0/0/0 |
| service frame (2.50 s, 96.3 %) | 14/14/14 | 4/6/9 | 0/0/0 |

**(b) LFW pairs** (152 people with 10 embedded images, 22 952 ordered pairs; share of Y's images within the tolerance of
one random image of X, mean of 5 draws):
| tolerance | median | 90th | 99th | 99.9th | maximum | P0 to P1 (rank) | P1 to P0 (rank) |
|---|---|---|---|---|---|---|---|
| 0.6 | 0.0 | 0.0 | 20.0 | 86.2 | 100.0 | 72.9 (99.82) | 19.9 (98.92) |
| 0.55 | 0.0 | 0.0 | 2.0 | 56.0 | 98.0 | 6.5 (99.44) | 0.0 |
| 0.5 | 0.0 | 0.0 | 0.0 | 16.0 | 82.0 | 0.0 | 0.0 |

**D73** (P0's 4 228 E35 clean frames against each of 415 LFW people's first image, and against P1's service picture):
| tolerance | median share | 90th | 99th | maximum | mean | P1 (rank among 415) |
|---|---|---|---|---|---|---|
| 0.6 | 0.00 | 0.12 | 18.37 | 97.78 | 0.76 (LFW pairs 0.76) | 60.31 (99.76) |
| 0.55 | 0.00 | 0.00 | 1.12 | 74.08 | | 13.01 (99.76) |
| 0.5 | 0.00 | 0.00 | 0.00 | 15.11 | | 0.12 (99.76) |

Readings: E40 a near look-alike pair (P1 to P0 0.1 point under the 99th percentile, so formally the fixed rule's second branch, whose label is misleading here; wording corrected in D63); D73's fixed rule is
degenerate (both medians 0); on the means webcam frames are not closer to strangers, and P1 ranks above 99.76 % of LFW
people as a match for P0: a near look-alike pair.

## 7zzk. A cap on the mean match distance of a streak (E42, 2026-12-18)

Method D64, fixed in commit `c21ce6a` before any run. The voter is reimplemented with one more running sum (match
distance of the frames entering the streak) and one more condition when it would fire; with the cap off it reproduces
the shipped simulation event for event on all material (3, 10 fps, every frame; cooldown 0 and 300 s). Private script
`h30_e42.py`. "Events" are firing frames with cooldown 0, as in the cross tests of 7zzf.

| | events | median | 90th | 99th | maximum |
|---|---|---|---|---|---|
| genuine (18 P0 units, 3 P1 clips, `real_dark_P0` with `small_then_full`; 19 logging units) | 15 248 | 0.348 | 0.423 | 0.456 | 0.497 |
| false name (P0 units against P1 only, P1 clips against P0 only, at 0.6) | 8 268 | 0.571 | | | 0.592 (minimum 0.537) |

Highest genuine unit medians: `tilt_nolamp_glasses_P0` 0.450, `tilt_nolamp_noglasses_P0` 0.422, `real_dark_P0` 0.407;
maximum `accessories_P0` 0.497. Shipped cooldown, at 3 fps, 10 fps and every frame, both directions: today 48 (unit or
clip, rate) cases with a false-name log.
| cap c | false-name logs left | genuine units lost or delayed by more than 1.0 s | rule |
|---|---|---|---|
| 0.45 | 0 | none | passes |
| 0.50 | 0 | none | passes |
| 0.55 | 11 cases (4 P0 units as P1) | none | fails |
| loosest passing value (grid 0.005) | 0.515 | none | |

## 7zzl. Decision sheet for `match_tolerance` and enrolment (E41, 2026-12-18)

Method D65, fixed in commit `c21ce6a` before any run. Stored embeddings; strangers recomputed with the E35 rosters (the
larger of the two picture sets). k = 5: medians over 5 draws. Cross: shipped cooldown, units or clips logged at 10 fps /
every frame against a set holding only the other person's pictures. Private script `h30_e41.py`.
| cell | P0 clean | P0 lowest | P0 levels < 90 | P1 pooled | P1 lowest | P0 units as P1 | P1 clips as P0 | strangers @10 / @30 | candidate |
|---|---|---|---|---|---|---|---|---|---|
| k1 min 0.5 | 93.6 | 65.8 | 7 | 92.4 | 61.8 | 0/0 | 0/0 | 0.11 / 0.86 | no |
| k1 min 0.55 | 97.1 | 80.4 | 6 | 94.9 | 69.1 | 6/9 | 0/0 | 0.84 / 3.62 | no |
| k1 min 0.6 (today) | 98.7 | 91.3 | 5 | 96.3 | 76.5 | 14/14 | 2/2 | 5.04 / 13.71 | no |
| k5 min 0.5 | 98.8 | 92.3 | 6 | 99.9 | 99.0 | 3/3 | 0/0 | 0.39 / 1.81 | no |
| k5 min 0.525 | 99.5 | 96.8 | 3 | 100.0 | 99.7 | 5/7 | 0/0 | 0.97 / 3.71 | no |
| k5 min 0.55 | 99.9 | 98.2 | 0 | 100.0 | 100.0 | 9/11 | 1/2 | 2.76 / 7.96 | no |
| k5 centroid 0.5 | 99.6 | 95.7 | 1 | 100.0 | 100.0 | 9/11 | 0/0 | 0.70 / 2.80 | no |
| k5 centroid 0.51 | 99.7 | 97.1 | 1 | 100.0 | 100.0 | 12/14 | 1/1 | 1.07 / 3.85 | no |
| k5 centroid 0.55 | 99.9 | 98.9 | 1 | 100.0 | 100.0 | 14/14 | 3/3 | 4.63 / 12.60 | no |

The P1 lowest segment of the one-picture cells is `walk_in_P1` 12 to 30 s (looking around). Median first log at 10 fps:
1.50 s for P0 (14 units) and 1.90 s for P1 (3 clips) in every cell. No candidate; the nearest cells (k5 min 0.525, k5
centroid 0.5) break only the cross test.

## 7zzm. Time-resolved diagnostics of the drift (E44, 2026-12-18)

Method D66, fixed in commit `c21ce6a` before any run. `small_then_full` boxes, every frame, 1 s bins; per-model scores
recomputed (shipped models). Private script `h30_e44.py`.

Spearman rho with the live share, raw / first differences (16 covariates; selected rows):
| covariate | `lens_teal_weak_P0` | `sweep_dim` 5 to 30 s | `walk_in_P1` 4 to 12 s |
|---|---|---|---|
| frame luma | -0.75 / -0.23 | -0.13 / -0.27 | +0.32 / +0.74 |
| frame G | -0.81 / -0.29 | -0.14 / -0.25 | +0.47 / +0.74 |
| frame R over B | -0.73 / +0.03 | +0.22 / +0.30 | +0.43 / +0.34 |
| face luma | +0.24 / -0.31 | -0.62 / -0.27 | +0.09 / -0.20 |
| face R over B | -0.09 / +0.22 | +0.75 / +0.12 | +0.33 / +0.61 |
| background sharpness | -0.13 / -0.69 | +0.19 / -0.41 | +0.80 / +0.88 |
| face sharpness (`soft`) | -0.53 / -0.17 | +0.58 / +0.27 | -0.04 / -0.34 |
| edge density below the face | -0.32 / -0.32 | -0.34 / -0.42 | +0.24 / +0.36 |
| box width | +0.16 / -0.31 | +0.13 / +0.40 | -0.46 / -0.61 |

Reading B. On the teal clip frame brightness rises by about 1 grey level (123 to 124) and frame R from 117 to 119 over 15
s; that slow creep is what the raw correlations pick up. The teal fall is in `2.7 V2` (53, 47, 17 % live in seconds 0 to
2; 3 to 23 % from 8 s) while `4 V1SE` stays at 90 to 100 %; in `sweep_dim` both models fall together between 11 and 25 s.

## 7zzn. Can the 85 px liveness gate go lower? (E47, 2026-12-18)

Method D67, fixed in commit `c21ce6a` before any run. Stored runs (liveness is stored at every width). Private script
`h30_e47.py`.
| width (px) | `far_upright_P1` frames / live % | `far_upright_2_P0` | `spoof_photo_small_P0` | `spoof_photo_held_by_P0` |
|---|---|---|---|---|
| 55 to 60 | 240 / 93 | 317 / 33 | 9 / 0 | 73 / 8 |
| 60 to 65 | 137 / 94 | 101 / 6 | 26 / 0 | 23 / 0 |
| 65 to 70 | 35 / 97 | 12 / 8 | 18 / 0 | 5 / 0 |
| 70 to 75 | 132 / 97 | 11 / 91 | 74 / 0 | 7 / 0 |
| 75 to 80 | 36 / 100 | 123 / 88 | 147 / 0 | 49 / 0 |
| 80 to 85 | 73 / 100 | 100 / 83 | 222 / 0 | 89 / 0 |

Over [W, 85): P0 83.0 % (W 80), 85.7 (75), 85.9 (70), 82.1 (65), 59.9 (60), 47.3 (55); P1 95.6 to 100 %. Attack events 0
at every gate and rate. No W passes.

## 7zzo. Lower-region luminance normalisation (E45, 2026-12-18)

Method D68, fixed in commit `c21ce6a` before any run. E39's lower mask; masked pixels scaled by clip(T / mask mean grey,
1, 3), hue kept; liveness rescored on stored boxes, every 3rd frame, largest face 85 px or wider. Private script
`h30_e45.py`.
| selection clip | frames | base | T 90 | T 120 |
|---|---|---|---|---|
| `sweep_tilt` | 570 | 15.8 | 0.5 | 0.0 |
| `real_cardigan_P0` (full-size boxes) | 151 | 27.2 | 95.4 | 100.0 |
| `real_nocardigan_P0` (full-size boxes) | 151 | 0.7 | 74.2 | 90.7 |
| `swap_photo_P0` real part | 89 | 38.2 | 83.1 | 83.1 |

T = 120 frozen (mean 68.5 against 63.3 %). Hold-out, live share base to N: `sweep_lossless` 95.8 to 35.6, `sweep_stream`
97.8 to 35.1, `sweep_dim` 69.1 to 22.4, `far_upright_P0` 100.0 to 58.4, `far_upright_2_P0` 96.3 to 26.9,
`far_upright_3_backlight_P0` 100.0 to 92.0, `backlight_P0` 99.6 to 91.2, `tilt_backlight_P0` 99.7 to 95.6,
`accessories_P0` 99.6 to 93.9, `tilt_lamp_glasses_P0` 97.3 to 96.5, `tilt_lamp_noglasses_P0` 99.4 to 99.2,
`tilt_nolamp_glasses_P0` 96.6 to 95.3. Fails (8 strong units lose more than 2 points); stopped there, the remaining
hold-out units and the attack phase were not run.


## 7zzp. dlib build, threads and landmark model (S2, 2026-12-18)

Method D70, fixed in commit `c21ce6a` before the run. In the fa-dev container (4 CPUs), one 200 px face of `enroll_P1`,
5 warm-up calls, median of 50 (i5-4570, CPU only). Private script `h30_s2.py`.
| threads | 5-point landmarks (shipped) | 68-point landmarks | landmarks alone 5 / 68 point |
|---|---|---|---|
| unset (shipped) | 240.9 ms | 242.3 ms | 0.9 / 1.8 ms |
| 1 | 241.6 | 241.1 | 0.9 / 1.8 |
| 2 | 239.6 | 240.8 | 0.8 / 1.8 |
| 4 | 240.0 | 240.8 | 0.8 / 1.8 |

dlib 20.0.1 (`DLIB_USE_BLAS`, `DLIB_USE_LAPACK`, `USE_AVX_INSTRUCTIONS` true; `DLIB_USE_CUDA` false); `face_recognition`
1.2.3 with `model='small'` as default. Best change 0.5 % (rule: at least 20 %).

## 7zzq. `identity_reuse_s` with two faces (S1, 2026-12-18)

Method D71, fixed in commit `c21ce6a` before the run. Private composite bag (approved; P0 and P1 `far_upright` 0 to 10 s,
320 by 480 crops side by side, lossless; never in git or a pack) and a one-face control. `scripts/bench_latency.sh` on
`c2343f1`, warm-up 20 s, 40 s, 1 run, both people enrolled (private set). i5-4570, CPU only. Private scripts
`h30_s1_bag.py`, `s1_bench.sh`, `s1_names.sh`.
| run | processed by recognition | faces with a reused name | end to end with a face p50 / p95 / max (n) |
|---|---|---|---|
| one face, reuse 0 | 4.0 Hz | 0 of 132 | 669 / 3201 / 3802 ms (108) |
| two faces, reuse 0 | 1.9 Hz | 0 of 150 | 3190 / 4559 / 5220 ms (48) |
| two faces, reuse 0.75 s | 1.9 Hz | 0 of 156 | 2442 / 3433 / 3933 ms (47) |
| two faces, reuse 1.5 s | 2.0 Hz | 0 of 158 | 2385 / 3161 / 3972 ms (54) |

Correction (2026-12-18, D82 round): this table first showed p95 / max under the heading p50 / p95; the p50 column is
added from the same summary files. Faces 167 to 190 px wide, centres about 320 px apart: closer than the cache's 2 widths, so reuse is off by design.
Offline (`eval_clip`, 300 frames, embedding 503 ms per frame for two faces): 600 of 600 faces named correctly, wrong
person 0, unknown shown as known 0 at reuse 0, 0.75 and 1.5 s. Judged live: P0 100.0 %, P1 79.0 % (97.3 % in the same
10 s of the original clip). Shipped vote: P0 logged at 1.50 to 1.67 s at every rate; P1 at 2.00 s at 3 fps, not within
the 10 s at 10 fps or every frame.

## 7zzr. OpenCV SFace against dlib, offline (S3, 2026-12-18)

Method D72, fixed in commit `c21ce6a` before the run. SFace 2021dec (OpenCV Zoo, SHA-256 `0ba9fbfa…4e79`), aligned with
five points from dlib's 68 landmarks on the shipped detector's boxes; 1 minus cosine. Same LFW images, E35 frames and P1
frames as the dlib numbers. Private script `h30_s3.py`, about 25 min of CPU for the embeddings.
| | dlib (L2) | SFace (1 minus cosine) |
|---|---|---|
| tolerance | 0.6 | 0.6725 |
| strangers per photo at 30 enrolled (E35 rosters, first image) | 13.66 % | 13.16 % |
| P0 clean pass, 17 units (median of 5 E35 pictures; range) | 99.5 % (97.9 to 99.9) | 97.6 % (95.6 to 99.4) |
| P0 lowest unit | 93.2 % | 74.0 % |
| P1 pooled pass (service picture; 2 741 frames) | 96.3 % | 95.2 % |
| time per 200 px face (median of 50) | 241.0 ms | 19.9 ms (with the landmarks) |

## 7zzs. The streak distance cap under stress (E49, 2026-12-18)

Method D74, fixed in commit `0687d0f` before the run. Streak mean match distance at firing, shipped vote, cooldown 0,
3 fps, 10 fps and every frame; each person's material against a set holding only the picture; a picture is not tested on
its source clip. Private script `h31_e49.py` (the reimplemented voter is checked against `ev.simulate_voter`).
| person | picture | genuine streaks | max genuine mean | min false mean | false below genuine |
|---|---|---|---|---|---|
| P0 | shipped enrolment | 20 400 | 0.505 | 0.573 | no |
| P0 | `far_upright_P0` 0.00 s | 18 311 | 0.490 | 0.562 | no |
| P0 | `sweep_lossless` 0.00 s | 18 934 | 0.566 | 0.504 | **yes** |
| P0 | `pose_grid_P0` 0.00 s | 18 923 | 0.521 | 0.544 | no |
| P0 | `accessories_P0` 0.63 s | 18 547 | 0.568 | 0.569 | no |
| P1 | service 2.50 s | 1 488 | 0.394 | 0.518 | no |
| P1 | E40 min 3.57 s | 1 480 | 0.452 | 0.513 | no |
| P1 | E40 median 4.53 s | 1 488 | 0.412 | 0.515 | no |
| P1 | E40 max 2.20 s | 1 507 | 0.449 | 0.554 | no |
| P1 | random 0.97 s | 1 487 | 0.397 | 0.546 | no |

Genuine means above 0.45 (shipped picture): `accessories_P0` 161 streaks (26.5 to 32.4 s), `tilt_nolamp_glasses_P0` 446
(23.2 to 38.1 s), `pose_grid_P0` 17 (41.8 to 42.3 s); none for any P1 picture. LFW (152 people, 22 952 ordered pairs,
99th percentile of the pair share 20.0 %, 225 look-alike pairs; 200 streaks of 8 per pair and draw): share of streaks
with mean at most 0.45 / 0.50 / 0.55: look-alike pairs 0.48 / 3.01 / 21.10 % (198 000 streaks), all pairs 0.19 / 1.30 /
8.87 % (628 000). Rule: (i) P0 1 of 5, P1 5 of 5; (ii) fails for the `sweep_lossless` picture; (iii) 3.01 % against 2 %.
(i) needs a cap of at least 0.570, (iii) at most 0.485: no cap passes.

## 7zzt. Enrolment look-alike warning (E48, 2026-12-18)

Method D75, fixed in commit `0687d0f` before the run. 152 LFW people, 22 952 ordered pairs, 245 confusable (pair share
at 0.6 at least 20 %); distance between one random image of each, 5 draws. Private script `h31_e49.py`.
| t | 0.55 | 0.58 | 0.60 | 0.62 | 0.64 | 0.65 | 0.66 | 0.67 | 0.68 | 0.70 | 0.72 | 0.75 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sensitivity % | 12.9 | 26.3 | 38.4 | 50.6 | 63.8 | 70.2 | 75.9 | 79.9 | 84.0 | 90.7 | 94.4 | 97.9 |
| all pairs flagged % | 0.17 | 0.41 | 0.72 | 1.30 | 2.26 | 2.94 | 3.78 | 4.80 | 6.07 | 9.50 | 14.00 | 23.03 |

No t reaches 90 % at 5 % flagged; best point 0.67. P0 and P1 (0.599) are flagged from t 0.60.

## 7zzu. What the E43 counts hide (E43b, 2026-12-18)

Method D76, fixed in commit `0687d0f` before the run. Stored E43 material. Private script `h31_e43b.py`.
| replay, cell | first log s, 3 / 10 fps / every (cooldown 300 s) | events, cooldown 0, 3 / 10 / every |
|---|---|---|
| dark close, `small` or `small_then_full` shipped | 10.67 / 10.40 / 10.40 | 3 / 15 / 38 |
| dark close, mean 0.85 (either input) | none | 0 / 0 / 0 |
| dark close, strict (either input) | none / none / 21.60 | 0 / 0 / 3 |
| full frame, `small` shipped | 12.67 / 11.60 / 11.53 | 15 / 31 / 37 |
| full frame, `small_then_full` shipped | 12.00 / 5.60 / 11.53 | 22 / 47 / 36 |
| full frame, 0.85 or strict (either input) | none | 0 / 0 / 0 |

Faster by more than 1.0 s against shipped-`small` (`small_then_full` shipped): `sweep_dim` 6.33 to 2.33 s (3 fps) and
5.50 to 1.80 s (10 fps), `accessories_P0` 3.33 to 1.67 s (3 fps), `tilt_lamp_glasses_P0` 4.67 to 2.67 s (3 fps),
`real_dark_P0` 4.30 to 1.50 s (10 fps); gained `real_dark_P0` at 3 fps (1.67 s). The other cells: see the private
report. 4.8 fps, five phase offsets, first log s (both detector inputs give the same unless noted): `walk_in_P1` 10.43 /
7.97 / 5.30 / 5.13 / 6.00 (spread 5.30, flagged); `sweep_lossless` and `sweep_stream` 1.67 to 1.83 (0.17);
`tilt_lamp_glasses_P0` 3.77 / 1.73 / 2.40 (2.17 with `small_then_full`) / 2.23 / 3.73 (3.50) (2.03).

## 7zzv. The 2.7 V2 model alone (E44b, 2026-12-18)

Method D77, fixed in commit `0687d0f` before the run. V2 live share per second from the stored E44 rows; pooled table
rescored on the E43 boxes (both models). Private script `h31_e44b.py`; the rescoring took about 20 min on 1 CPU (output files 12:38 to 12:59).
| covariate | teal 0 to 15 s (raw / diff) | `walk_in_P1` 4 to 12 s | `sweep_dim` 5 to 30 s |
|---|---|---|---|
| frame R over B | -0.77 / -0.40 | -0.51 / -0.71 | +0.19 / +0.13 |
| frame luma | -0.70 / +0.13 | +0.02 / -0.32 | -0.09 / -0.33 |
| face luma | +0.19 / -0.61 | +0.32 / +0.32 | -0.51 / -0.36 |
| face R over B | -0.15 / -0.20 | -0.63 / -0.79 | +0.51 / +0.03 |
| face sharpness | -0.39 / -0.03 | +0.37 / +0.46 | +0.40 / +0.23 |
| background sharpness | -0.01 / +0.09 | -0.24 / -0.32 | -0.10 / -0.36 |
| face width | +0.17 / +0.13 | +0.41 / +0.75 | -0.01 / +0.35 |
| box centre y | +0.20 / +0.58 | -0.34 / -0.14 | +0.53 / +0.14 |

No covariate passes the reading (all 16 in the private report). Pooled V2 / V1SE live share by face luma, faces of 85 px
or more (n):
| group | 30 to 40 | 40 to 50 | 50 to 60 | 60 to 70 | 70 to 80 | 80 to 90 | 90 to 100 |
|---|---|---|---|---|---|---|---|
| P0 real | 100 / 98 (425) | 96 / 98 (85) | 81 / 94 (1 626) | 70 / 89 (3 251) | 75 / 80 (1 945) | 46 / 69 (380) | (1) |
| P1 | 41 / 100 (305) | 38 / 98 (695) | 78 / 96 (746) | 86 / 100 (350) | (5) | (4) | (2) |
| replay fakes | (0) | (4) | 67 / 22 (81) | 53 / 11 (228) | 42 / 11 (651) | 23 / 3 (358) | 19 / 11 (188) |

Replay fakes brighter than 100: 1 601. Luma reading not reached (P0 40 to 50 and P1 70 to 80 under 100 faces).

## 7zzw. Which BLAS dlib uses (S2b, 2026-12-18)

Method D78, fixed in commit `0687d0f` before the run. `ldd` on `_dlib_pybind11` in fa-dev: `libblas.so.3` and
`liblapack.so.3`, alternatives pointing to the reference BLAS (`blas/libblas.so.3.12.0`). Throwaway container from the
same image, removed after the run; private scripts `h31_s2b.py`, `s2b.sh`. One 200 px face of `enroll_P1`, 5 warm-up
calls, median of 50 (i5-4570, CPU only, 4 CPUs for the container; GNOME Resources and a browser open):
| BLAS | threads | ms per face (p10 to p90) |
|---|---|---|
| reference (shipped image) | 1 | 239.7 (239.2 to 240.5) |
| OpenBLAS 0.3.26 pthread | 1 | 22.0 (21.7 to 22.6) |
| OpenBLAS 0.3.26 pthread | 4 | 18.6 (18.1 to 20.8) |

Agreement on 500 faces: largest L2 difference 1.4e-6, median 9.3e-7.

## 7zzx. SFace: lowest unit, cross test and look-alike rank (S3b, 2026-12-18)

Method D79, fixed in commit `0687d0f` before the run. Alignment as S3; every face of the 18 P0 units embedded (about
20 min on 1 CPU, output files 13:02 to 13:22), second LFW pool embedded. Private script `h31_s3b.py`.
| | SFace at 0.6725 | dlib at 0.6 |
|---|---|---|
| lowest P0 unit (E35 draws) | `backlight_P0` 66.2 to 74.0 % (4 draws), `accessories_P0` 94.6 % (1) | 88.6 to 100 % on the same frames |
| P0 units logged as P1, 3 / 10 fps / every | 4 / 4 / 5 | 14 / 14 / 14 |
| P1 clips logged as P0 (5 P0 pictures) | 0 for every picture | 0 to 2 |
| P0 to P1 share [LFW rank] | 0.2 % [92.08] | 72.9 % [99.82] |
| P1 to P0 share [LFW rank] | 0.0 % [0.00] | 10.8 % [98.19] |
| LFW 99th percentile | 14.0 % | 20.0 % |

## 7zzy. OpenBLAS operating point (E52, 2026-12-18)

Method D82, fixed in commit `a085580` before the run. Main `d87a701`; a private scratch copy of `scripts/bench_latency.sh`
(`bench_ob.sh`) installs `libopenblas0-pthread` in the throwaway `fa_bench` container and switches the `libblas.so.3`
and `liblapack.so.3` alternatives before the build; the resolved BLAS is written per run. Bags of D71 (one face, and the
two-face composite; private, never in git or a pack). Warm-up 20 s, 40 s, one run each; summaries written 15:14 to
15:37. CPU per process sampled from `/proc` every 2 s inside the container (private `cpu_sampler.py`, `e52_cpu.py`).
i5-4570, CPU only; browser and system monitor closed by the user.
| run (BLAS, threads, faces, offered) | recognition / anti-spoofing Hz | end to end with a face p50 / p95 / max ms (n) | CPU cores anti-spoofing / recognition / all |
|---|---|---|---|
| reference, 1 face, 10 Hz | 3.9 / 3.9 | 377 / 1211 / 1974 (124) | 1.18 / 0.83 / 2.07 |
| reference, 2 faces, 10 Hz | 1.9 / 1.4 | 2624 / 3696 / 4294 (54) | 2.45 / 0.97 / 3.47 |
| OpenBLAS 1, 1 face, 10 Hz | 9.8 / 9.8 | 59 / 78 / 108 (343) | 0.74 / 0.50 / 1.37 |
| OpenBLAS 1, 1 face, 30 Hz | 16.5 / 15.7 | 46 / 81 / 152 (536) | 1.03 / 0.63 / 1.82 |
| OpenBLAS 1, 2 faces, 10 Hz | 9.4 / 9.4 | 70 / 76 / 218 (374) | 0.84 / 0.55 / 1.49 |
| OpenBLAS 1, 2 faces, 30 Hz | 10.4 / 10.1 | 72 / 180 / 537 (400) | 1.18 / 0.62 / 1.92 |
| OpenBLAS 1, 2 faces, 30 Hz, repeat | 10.1 / 9.5 | 87 / 332 / 895 (366) | 1.46 / 0.61 / 2.19 |
| OpenBLAS 2, 1 face, 10 Hz | 5.7 / 5.6 | 121 / 137 / 340 (187) | 1.32 / 0.66 / 2.05 |
| OpenBLAS 2, 1 face, 30 Hz | 9.8 / 9.4 | 120 / 378 / 728 (307) | 1.89 / 0.96 / 2.95 |
| OpenBLAS 2, 2 faces, 10 Hz | 5.2 / 5.1 | 144 / 622 / 1062 (201) | 1.57 / 0.86 / 2.50 |
| OpenBLAS 2, 2 faces, 30 Hz | 8.5 / 6.5 | 212 / 962 / 1784 (257) | 2.26 / 1.08 / 3.43 |

Vote replay (private `h32_e52v.py`; stored E43 material, shipped-`small` boxes, shipped vote, 10 phases; every frame has
one phase). First log min / median / max, seconds:
| unit | 4.8 fps (today) | 10 fps | 15.7 Hz (measured) | every frame |
|---|---|---|---|---|
| `walk_in_P1` | 5.13 / 6.02 / 16.07 | 5.77 / 5.80 / 6.03 | 5.80 / 11.02 / 16.07 | 16.03 |
| `sweep_dim` | 2.23 / 5.78 / 27.70 | 1.87 / 2.13 / 5.50 | 1.87 / 2.00 / 2.23 | 1.87 |
| `real_dark_P0` (phases logged) | 11.37 (1 of 10) | 4.03 / 4.30 / 9.97 (10) | 4.03 / 4.30 / 4.40 (10) | 4.03 |
| `lens_teal_weak_P0` (phases logged) | 1.70 / 1.85 / 4.97 (6 of 10) | 1.57 / 2.85 / 4.13 (6) | 4.70 / 4.98 / 5.27 (2) | not logged |
| `spoof_screen_fullframe_P0` (replay) | 11.53 / 12.27 / 23.50 | 11.37 / 11.53 / 11.60 | 11.50 / 11.60 / 13.23 | 11.53 |
| `spoof_screen_close_dark_P0` (replay) | 10.57 / 10.65 / 10.73 | 10.40 / 10.43 / 10.47 | 10.43 / 10.43 / 10.47 | 10.40 |

`walk_in_P1` latest first log and spread at 3 / 6 / 8 / 15 fps: 16.43 (11.40), 9.93 (4.13), 16.07 (10.30), 16.03
(10.23) s. Corrected 2026-12-27 (the first version said every other unit stayed within 1.0 s): the fragile units of D62
(`sweep_lossless`, `sweep_stream`, `tilt_lamp_glasses_P0`) and the other P0 units stay within 1.0 s of their 4.8 fps
medians at every rate; `sweep_dim` (3, 8, 10, 15, 15.7 fps and every frame), `lens_teal_weak_P0` (3, 6, 15, 15.7 fps
and every frame) and `real_dark_P0` (8, 10, 15, 15.7 fps and every frame) do not. At 10 and 15 fps the 10 phases are only
3 and 2 distinct frame grids of the 30 fps source (D89), so their spreads are not evidence of stability.
The five attack clips with 0 events give 0 in every phase at every rate. `walk_in_P1` streak means when a streak first
has 5 frames and 1.5 s: 3 fps 0.660 median (83.0 % at or above 0.6, 47 streaks), 10 fps 0.696 (74.0 %, 50), every
frame 0.713 (100 %, 3). `min_mean_liveness` 0.55, 0.60 and 0.65 at 15.7 Hz: identical first logs on `walk_in_P1`,
`far_upright_P1` and both replays (report only).

## 7zzz. Two embedders in agreement (E53, 2026-12-18)

Method D84, fixed in commit `a085580` before the run. A frame is named X only if dlib and SFace both put it within
tolerance of X's picture. SFace aligned as S3; the 27 E27 degradation levels of `far_upright_P0` and `sweep_lossless`
embedded with SFace on the E35 frames and boxes (1 CPU, 15:39 to 15:46), the analysis 15:46 to 16:24. Private script
`h32_e53.py`. In-sample on P0 and P1. Cross columns: units or clips logged as the other person at 10 fps / every frame,
median over P0 pictures [max].
| dlib / SFace | P0 clean % | P0 lowest unit % | levels below 90 % | P1 pooled % | P1 lowest segment % | P0 units as P1 | P1 clips as P0 | strangers at 10 / 30 enrolled % |
|---|---|---|---|---|---|---|---|---|
| 0.6 / none (shipped) | 99.5 | 93.2 | 2 | 96.3 | 76.5 | 14 / 14 | 2 / 3 [3 / 3] | 5.22 / 14.06 |
| 0.55 / none | 94.2 | 66.1 | 7 | 94.9 | 69.1 | 6 / 9 | 0 / 0 [1 / 1] | 0.87 / 3.55 |
| 0.5 / none | 68.4 | 8.2 | 27 | 92.4 | 61.8 | 0 / 0 | 0 / 0 | 0.11 / 0.82 |
| none / 0.6725 | 97.6 | 74.0 | 5 | 95.2 | 68.1 | 4 / 5 | 0 / 0 | 4.58 / 13.16 |
| 0.5 / 0.6 | 63.6 | 7.0 | 27 | 92.0 | 59.6 | 0 / 0 | 0 / 0 | 0.00 / 0.02 |
| 0.5 / 0.6725 | 67.5 | 7.8 | 27 | 92.3 | 61.0 | 0 / 0 | 0 / 0 | 0.02 / 0.07 |
| 0.5 / 0.75 | 68.3 | 8.2 | 27 | 92.3 | 61.0 | 0 / 0 | 0 / 0 | 0.05 / 0.20 |
| 0.55 / 0.6 | 83.6 | 37.4 | 9 | 93.9 | 63.0 | 0 / 0 | 0 / 0 | 0.02 / 0.05 |
| 0.55 / 0.6725 | 93.1 | 63.6 | 9 | 94.3 | 65.4 | 0 / 1 | 0 / 0 | 0.10 / 0.33 |
| 0.55 / 0.75 | 94.2 | 65.7 | 7 | 94.4 | 65.9 | 4 / 5 | 0 / 0 [1 / 1] | 0.33 / 1.04 |
| 0.6 / 0.6 | 88.7 | 59.7 | 6 | 94.3 | 64.0 | 0 / 0 | 0 / 0 | 0.05 / 0.18 |
| 0.6 / 0.6725 | 97.3 | 74.0 | 5 | 94.9 | 66.9 | 3 / 3 | 0 / 0 | 0.43 / 1.29 |
| 0.6 / 0.75 | 99.0 | 91.8 | 4 | 95.1 | 68.4 | 13 / 13 | 0 / 0 [3 / 3] | 1.54 / 4.53 |

The lowest P1 segment is `walk_in_P1` 12 to 30 s in every row. Candidate rule of E41 (P0 clean 98.7 %, at most 5
levels, lowest 95 %; P1 pooled 98.7 %, lowest 95 %; 0 cross logs; strangers at 30 at most 4 %): no cell passes; the
shipped row itself fails the P1 conditions.

## 7zzza. A camera-sized drift on V2 (E54, 2026-12-18)

Method D85, fixed in commit `a085580` before the run. `lens_teal_weak_P0`, `small_then_full` boxes, faces of 85 px or
more; window A 0 to 3 s, B 12 to 15 s, 90 faces each. Changes applied to the whole frame before the liveness crop; both
models rescored (1 CPU, under 1 min). Private script `h32_e54.py`.
| window | variant | V2 live % | V2 mean real score | V1SE live % | frame luma after |
|---|---|---|---|---|---|
| A | null | 38.9 | 0.431 | 100.0 | 123.02 |
| A | luma +1.3 | 35.6 | 0.419 | 100.0 | 124.23 |
| A | R +2 | 28.9 | 0.415 | 100.0 | 123.65 |
| A | both | 30.0 | 0.405 | 100.0 | 124.86 |
| A | 5 times both | 66.7 | 0.540 | 100.0 | 132.50 |
| B | null | 10.0 | 0.307 | 98.9 | 124.02 |
| B | reverse of both | 14.4 | 0.326 | 96.7 | 122.24 |

Fixed rule: both on A -8.9 points, reverse on B +4.4 (both under 10), 5 times both +27.8 (over 20): not enough.

## 7zzzb. Enrolment jitter (E46, 2026-12-18)

Method D69 (as D86), fixed before the run. Enrolment `num_jitters` 1 and 10; P0 stand-in frame 49 of `pose_grid_P0`
(0.164 from the shipped enrolment), P1 frame 75 of `enroll_P1`; tolerance 0.6. Wall time 15 s (stored embeddings).
Private script `h32_e46.py`.
| clip | faces | jitter 1 % | jitter 10 % | change |
|---|---|---|---|---|
| `backlight_P0` | 362 | 90.9 | 86.5 | -4.4 |
| `pose_grid_P0` | 477 | 86.8 | 87.8 | +1.0 |
| `far_upright_P1` | 1801 | 99.7 | 99.7 | +0.1 |
| `walk_in_P1` | 940 | 89.8 | 90.4 | +0.6 |
| strangers (600 LFW, seed 69) | 600 | 0.83 | 1.67 | +0.83 |

Rule: lowest clip gains 1.0 point (need at least 1), strangers +0.83 (allowed 0.5): rejected.

## 7zzzc. V2 per frame (E44c, 2026-12-18)

Method D87, fixed in commit `a085580` before the run. Largest face of 85 px or more, `small_then_full` boxes of the E43
material, both models rescored (1 CPU, 16:24 to 16:41). P1 every frame (`enroll_P1`, `far_upright_P1`, `walk_in_P1` from
4 s), P0 the 18 real units every 3rd frame. Private script `h32_e44c.py`. AUC for V2 real score at least 0.5;
C = (Kendall tau-b + 1) / 2 with the V2 real score.
| covariate | P0 AUC | P1 AUC | P0 C | P1 C |
|---|---|---|---|---|
| face luma | 0.440 | 0.752 | 0.443 | 0.635 |
| face R over B | 0.546 | 0.278 | 0.483 | 0.380 |
| face width | 0.683 | 0.581 | 0.597 | 0.546 |
| face centre y | 0.530 | 0.778 | 0.529 | 0.661 |
| face sharpness | 0.544 | 0.711 | 0.513 | 0.613 |
| background sharpness | 0.254 | 0.725 | 0.413 | 0.642 |

Faces: P0 7325 (V2 live 72.8 %), P1 2085 (60.3 %). No covariate at 0.80 or 0.20 for both people in the same direction.
P1 faces below face luma 50: `enroll_P1` 151 of 151, `far_upright_P1` 1 of 862, `walk_in_P1` 4 to 12 s 212 of 240,
12 to 30 s 375 of 540, 30 s to the end 260 of 292.

## 7zzzd. SFace alignment on the weak unit (S3c, 2026-12-18)

Method D88, fixed in commit `a085580` before the run. `backlight_P0`, 219 E35 clean frames; the five E35 `pose_grid_P0`
pictures re-embedded per alignment; SFace, 1 minus cosine at 0.6725 (1 CPU, about 1 min). Private script `h32_s3c.py`.
| alignment | pass rate per picture % | median % |
|---|---|---|
| (1) five points from dlib's 68 landmarks (as S3) | 93.2, 97.7, 74.0, 66.2, 71.2 | 74.0 |
| (2) dlib 5-point model, similarity on eyes and nose | 50.2, 63.9, 54.8, 45.2, 72.6 | 54.8 |
| (3) none, box plus 20 %, 112 px | 100.0, 99.5, 74.0, 77.6, 15.1 | 77.6 |

## 7zzze. A tolerant streak (E55 and Q13, 2026-12-27)

Method D89, fixed in commit `d4395f8` before the run. E43 material, shipped-`small` boxes, shipped cooldown; 200
jittered draws per rate (seed 55) at 4.8, 10 and 15.7 fps, one draw at every frame (30 fps). Private scripts
`h33_e55.py` and `h33_e55b.py` (offline, 4 CPUs, about 5 min). Checks: the recovered E52 replay equals the stored report
line for line; the variant with X = 0 matches `ev.simulate_voter` on 4 209 runs (0 mismatches).

Q13, every frame: unbroken live runs of the expected name (a not-live frame or a gap over 1.0 s ends a run).
| unit | frames with the name | live % | runs | frames median / p90 / longest | longest s | runs of 1.5 s or more |
|---|---|---|---|---|---|---|
| `walk_in_P1` 4 to 17 s | 348 | 83.9 | 33 | 4 / 20 / 68 | 2.50 | 1 |
| `lens_teal_weak_P0` | 446 | 70.6 | 87 | 2 / 7 / 39 | 1.33 | 0 |
| `spoof_screen_fullframe_P0` | 941 | 53.9 | 60 | 2 / 29 / 61 | 2.00 | 5 |
| `spoof_screen_close_dark_P0` | 1197 | 17.4 | 29 | 1 / 13 / 67 | 2.20 | 2 |

Deterministic grids of `ev.subsample` (start frame 0 / 1 / 2), shipped vote, first log s: `walk_in_P1` 10 fps 5.80 /
6.03 / 5.77, 15 fps 5.80 / 16.03; `lens_teal_weak_P0` 10 fps none / 4.13 / 1.57, 15 fps none / none; `sweep_dim` 10 fps
5.50 / 2.13 / 1.87, 15 fps 2.00 / 2.23; `real_dark_P0` 10 fps 4.30 / 4.03 / 9.97, 15 fps 4.40 / 4.03.

| vote | `walk_in_P1` median first log s, 4.8 / 10 / 15.7 / every | p90 at 4.8 | `lens_teal_weak_P0` logged % of draws, 4.8 / 10 / 15.7 / every | R1 to R4 |
|---|---|---|---|---|
| shipped | 6.00 / 5.83 / 5.83 / 16.03 | 15.90 | 79.0 / 56.5 / 12.5 / 0.0 | R1 7 breaks, R2 1 |
| X 0.20, G 0.5 or none | 5.33 / 4.97 / 4.90 / 4.87 | 6.33 | 97.5 / 100 / 100 / 100 | candidate |
| X 0.34 or 0.50, G 0.5 or none | about 5.10 / 4.93 / 4.90 / 4.87 | about 5.3 | 98.0 to 98.5 / 100 / 100 / 100 | candidate |

`walk_in_P1` is logged in 100 % of draws for every vote. R2 set: the 17 units that the shipped vote logs in at least
95 % of draws at 4.8 fps. Cross test unchanged in every cell (P0 units as P1 14, P1 clips as P0 3, as shipped). The
five attack clips give 0 events in every cell, draw and rate. Both replays (small boxes) are logged in 100 % of draws in
every cell, with the same or a later median than shipped. Report only, replays with `small_then_full` boxes: the
full-frame replay's median first log is 5.53 to 5.60 s in the tolerant cells at 10, 15.7 fps and every frame, against
5.60 / 11.47 / 11.53 s for the shipped vote. Events at cooldown 0 (`h33_e55b.py`, median over draws, reported not judged):
| replay (boxes) | shipped 4.8 / 10 / 15.7 / every | X 0.20 4.8 / 10 / 15.7 / every | X 0.50 every |
|---|---|---|---|
| full-frame (`small`) | 21 / 35 / 44 / 37 | 29 / 62 / 97 / 187 | 223 |
| full-frame (`small_then_full`) | 29 / 46 / 50 / 36 | 38 / 82 / 127 / 248 | 298 |
| close dark (`small`) | 5 / 12 / 19 / 38 | 6 / 13 / 21 / 42 | 44 |

Branch `h33-tolerant-streak` (pull request #46, not merged): `max_not_live_share` default 0.0 (off), five new tests,
`pytest` 196 passed in `fa-dev`; its voter matches the E55 voter on 7 808 runs with 0 mismatches.

Added 2026-12-29 from the stored E55 report (`e55_report.txt`, private, unchanged since 2026-12-27) for the R2 set:
the shipped vote logs 17 of 25 real units in at least 95 % of draws at 4.8 fps (14 of the 22 P0 units, all three P1
clips). Not in the set, with the share of draws that log them: `sweep_tilt` 0 %, `real_cardigan_P0` 0 %,
`real_nocardigan_P0` 0 %, `swap_photo_P0` real part 2 %, `lens_black_weak_P0` 0 %, `lens_black_centred_P0` 0 %,
`lens_teal_weak_P0` 79 %, `real_dark_P0` 35 % (100 % with `small_then_full`).

## 7zzzf. Two embedders at the vote level (E53b, 2026-12-27)

Method D91, fixed in commit `d4395f8` before the run. Stored S3 / S3b SFace and dlib distances, P0 enrolled with the
five E35 `pose_grid_P0` pictures (median; logged with at least 3 of 5), D89 draws. Private script `h33_e53b.py` (offline,
4 CPUs, about 8 min). Same verdicts under the shipped vote and the E55 vote (X 0.20, G 0.5).
| cell | (i) | (ii) | (iii) P0 units as P1 / P1 clips as P0 | (iv) strangers at 30 % | P0 faces named P1, frame share % | result |
|---|---|---|---|---|---|---|
| dlib 0.6 alone (shipped) | ok | ok | 14 / 3 | 14.06 | 58.5 | no |
| 0.6 AND SFace 0.6 | ok | ok | 0 / 0 | 0.18 | 0.0 | candidate |
| 0.6 AND SFace 0.6725 | ok | ok | 3 / 0 | 1.29 | 3.0 | candidate |
| 0.6 AND SFace 0.75 | ok | ok | 13 / 3 | n/a | 20.0 | no |
| 0.55 AND SFace 0.6725 | `accessories_P0` at 10 fps | ok | 0 / 0 at 10 fps, 1 / 0 every frame | n/a | n/a | no |
| 0.55 AND SFace 0.75 | `accessories_P0` at 10 fps | ok | 4 to 5 / 0 to 1 | n/a | n/a | no |

`accessories_P0` under the 0.55 cells: live 99 %, median width 164 px, so it is not a named exception. Under 0.6 AND
SFace 0.6 every P0 unit is logged within 0.33 s of the reference (for example `backlight_P0` 1.60 against 1.67 s at
10 fps). P1 clips are unchanged by the AND: `enroll_P1` 1.57 / 1.50 s, `far_upright_P1` 1.93 / 1.90 s, `walk_in_P1`
5.83 / 16.03 s under the shipped vote and 4.97 / 4.87 s under the E55 vote (10 fps / every frame). Strangers per photo
only (one LFW photo per draw).

## 7zzzg. What else changes on the teal clip? (E56, 2026-12-27)

Method D90, fixed in commit `d4395f8` before the run. Private script `h33_e56.py` (1 CPU, about 4 min). (a) The lens
clips are 15.0 s long, so the 10 s bins give no reading. 3 s bins, report only (V2 live % per bin; teal: sharpness and
width per bin):
| clip | V2 live % per 3 s bin | V1SE live % | other |
|---|---|---|---|
| `lens_teal_weak_P0` | 26.7, 53.3, 20.0, 13.3, 6.7 | 93 to 100 | sharpness 1993, 2237, 2399, 2267, 2259; width 203 to 198 px; centre x 427 to 433 |
| `lens_black_weak_P0` | 16.7, 20.0, 30.0, 23.3, 26.7 | about 0 | |
| `lens_black_centred_P0` | 66.7, 46.7, 43.3, 56.7, 80.0 | | |

(b) Re-detection with the shipped detector, `small_then_full`, confidence 0.6; n = 90 frames per variant. Unsharp amount
0.300 (sharpness 1993 to 2552, +28 %); blur sigma 0.490 on B (2282 to 1787).
| window | variant | V2 live % | V2 mean real score | V1SE live % | median width px |
|---|---|---|---|---|---|
| A | V0 null | 38.9 | 0.431 | 100 | 203 |
| A | V1 face 3 % smaller | 61.1 | 0.538 | 100 | 198 |
| A | V2 shift 9 px right, 5 px up | 74.4 | 0.614 | 100 | 201 |
| A | V3 sharpness +27 % | 20.0 | 0.339 | 97.8 | 203 |
| A | V4 all three | 74.4 | 0.613 | 100 | 195 |
| A | V5 face 15 % smaller | 100 | 0.958 | 100 | 178 |
| B | V0 null | 10.0 | 0.307 | 98.9 | 199 |
| B | reverse of V4 | 18.9 | 0.375 | 56.7 | 206 |

Rule of D90: V4 on A +35.6 points, the reverse on B +8.9, V5 +61.1: neither "enough" nor "not enough".

## 7zzzh. `process_every_n_frames` and the held rate (E52b, 2026-12-27)

Method D92, fixed in commit `d4395f8` before the run. Throwaway `fa_bench` container, OpenBLAS with
`OPENBLAS_NUM_THREADS` 1 (checked in the container), `process_every_n_frames` set in the container's installed
`params.yaml` (checked), bags of D71 offered at 30 Hz, warm-up 20 s, 40 s; browser and system monitor closed by the user.
i5-4570, CPU only. Scratch copy of `scripts/bench_latency.sh` (private).
| run | listener received % | recognition / anti-spoofing Hz | end to end p50 / p95 / max ms (n) | gap median / p95 ms (ratio) | CPU cores anti-spoofing / recognition / total |
|---|---|---|---|---|---|
| n 6, one face | 81 | 4.0 / 4.0 | 92 / 108 / 123 (135) | 237 / 353 (1.49) | 0.39 / 0.35 / 0.93 |
| n 6, two faces | 34 | 1.8 / 1.7 | 119 / 139 / 188 (67) | 553 / 1043 (1.88) | 0.22 / 0.19 / 0.60 |
| n 6, two faces, repeat (unplanned) | 76.6 | 3.9 / 3.9 | 113 / 130 / 152 (157) | 248 / 319 (1.29) | 0.50 / 0.45 / 1.14 |
| n 3, one face | 53 | 5.5 / 5.5 | 67 / 99 / 252 (190) | 160 / 328 (2.05) | 0.62 / 0.26 / 1.01 |
| n 3, two faces | 51 | 5.2 / 5.1 | 91 / 109 / 132 (202) | 175 / 290 (1.66) | 0.65 / 0.38 / 1.17 |

Gaps are between processed frames on the anti-spoofing output (`faces_verified`) within the 40 s window; on the recognition output
they are 241 / 339, 487 / 1010, 254 / 324, 166 / 293 and 173 / 300 ms. The repeat of the two-face run was not in the method; both runs are reported.

## 7zzzi. What makes V2 flicker? (E57, 2026-12-27)

Method D94, fixed in commit `c06618d` before the run. Every changed frame re-detected (`small_then_full`, confidence
0.6), largest face of 85 px or more, both models; 90 frames per window. Private script `h34_e57.py` (3 CPUs, about 8 min
for Part A; 2 CPUs, about 3 min for Part B). Null check: windows 1 and 2 give 38.9 and 10.0 % as in E56.

Part A, V2 live % over the 8 directions (N, NE, E, SE, S, SW, W, NW), range in points:
| window | null V2 / V1SE / combined live % | m 1 range | m 2 per direction | m 2 range | m 4 range | m 9 range |
|---|---|---|---|---|---|---|
| 1 `lens_teal_weak_P0` 0 to 3 s | 38.9 / 100 / 82.2 | 13.3 | 68.9 72.2 32.2 30.0 24.4 23.3 38.9 46.7 | 48.9 | 77.8 | 85.6 |
| 2 `lens_teal_weak_P0` 12 to 15 s | 10.0 / 98.9 / 57.8 | 21.1 | 60.0 54.4 24.4 37.8 40.0 50.0 16.7 70.0 | 53.3 | 65.6 | 97.8 |
| 3 `lens_black_centred_P0` 0 to 3 s | 75.6 / 0.0 / 8.9 | 18.9 | 90.0 87.8 84.4 94.4 82.2 88.9 77.8 88.9 | 16.7 | 24.4 | 20.0 |
| 4 `lens_black_centred_P0` 12 to 15 s | 73.3 / 0.0 / 0.0 | 35.6 | 85.6 90.0 82.2 92.2 97.8 88.9 75.6 86.7 | 22.2 | 33.3 | 21.1 |
| 5 `walk_in_P1` 12 to 15 s | 2.2 / 100 / 36.7 | 4.4 | 2.2 0.0 4.4 1.1 3.3 5.6 4.4 0.0 | 5.6 | 5.6 | 10.0 |

Combined live % at m 2 (min to max over directions): 74.4 to 97.8, 65.6 to 100, 5.6 to 16.7, 2.2 to 21.1, 33.3 to 38.9.
V1SE at m 2: 96.7 to 100 on windows 1, 2 and 5, 0 to 2.2 on 3 and 4 (at m 9 on window 2: 24.4 to 100). Box: exactly
the null box moved by the shift in 0.0 to 3.8 % of frame and direction pairs; 7.6 to 8.0 distinct boxes per frame over
the 8 directions (no quantisation). **Rule of D94: in between** (20 points or more on windows 1, 2, 4; under 10 on 5).

Part A2 (report only), `walk_in_P1` 4 to 17 s, every frame, stored E44c V2 and stored boxes: 390 faces, 389
consecutive pairs, 12.97 s. Mean change between consecutive frames: centre 2.23 px, width 1.66 px.
| verdict | live % | flips | flips per s | box moved 2 px or more: flips / non-flips |
|---|---|---|---|---|
| V2 alone (0.5) | 28.7 | 38 | 2.93 | 26.3 % / 37.0 % |
| combined (mean of both models, 0.5) | 76.9 | 64 | 4.94 | 28.1 % / 37.5 % |

Part B, `lens_teal_weak_P0`:
| window | dose (mean `soft` change) | amount | V2 live % | V2 mean real | V1SE live % | combined live % |
|---|---|---|---|---|---|---|
| A | null | 0 | 38.9 | 0.431 | 100 | 82.2 |
| A | +9.4 % | unsharp 0.125 | 36.7 | 0.436 | 98.9 | 87.8 |
| A | +20.2 % | unsharp 0.233 | 26.7 | 0.399 | 97.8 | 85.6 |
| A | +27.0 % | unsharp 0.300 | 20.0 | 0.347 | 97.8 | 77.8 |
| A | +39.8 % | unsharp 0.433 | 21.1 | 0.333 | 98.9 | 66.7 |
| B | null | 0 | 10.0 | 0.307 | 98.9 | 57.8 |
| B | -9.6 % | blur sigma 0.408 | 7.8 | 0.326 | 96.7 | 64.4 |
| B | -19.4 % | blur sigma 0.478 | 13.3 | 0.371 | 100 | 67.8 |
| B | -29.5 % | blur sigma 0.562 | 21.1 | 0.408 | 100 | 82.2 |

**Rule of D94: "does not"** (the A series rises by 1.1 points, one face in 90, from +27 to +40 %). Part C not run
(D20).

## 7zzzj. Is the flicker the combined score at the line, and do large faces matter? (E58, 2026-12-29)

Method D100, fixed in commit `17368db` before the run. No re-scoring: stored per-frame rows of both real scores (E44c,
E44, E44b), `small_then_full` boxes, largest face of 85 px or more carrying the unit's person. Check: every row joined a
stored frame and the mean of the two stored model scores equals the stored combined score within 1e-5 on every row.
Private script `h35_e58.py`, 1 CPU, 39 s. Pairs are consecutive kept rows at most 1.0 s apart. The P0 rows are every
third face, so their flip rates compare only within a unit.

Part A. Combined = mean of the two real scores; the line is 0.5.
| unit | rows | within 0.05 / 0.10 of the line % | mean V2 / V1SE / combined | variance share V2 / V1SE / covariance | flips per s V2 / V1SE / combined | live % V2 / V1SE / combined | P(live after live) against live share |
|---|---|---|---|---|---|---|---|
| `far_upright_P0` (reference, every 3rd face) | 563 | 0.4 / 0.4 | 0.860 / 0.989 / 0.924 | 0.94 / 0.01 / 0.05 | 0.57 / 0.00 / 0.00 | 94.0 / 100.0 / 100.0 | 1.000 / 1.000 |
| `walk_in_P1` 4 to 17 s | 363 | 33.9 / 52.3 | 0.366 / 0.878 / 0.622 | 1.13 / 0.22 / -0.36 | 2.93 / 0.62 / 4.94 | 30.9 / 96.7 / 82.6 | 0.893 / 0.826 |
| `lens_teal_weak_P0` | 451 | 32.6 / 57.4 | 0.369 / 0.754 / 0.562 | 0.57 / 0.25 / 0.18 | 9.33 / 0.80 / 11.67 | 24.2 / 98.7 / 70.3 | 0.725 / 0.703 |
| `spoof_screen_fullframe_P0` (fake part) | 1 080 | 12.0 / 22.8 | 0.535 / 0.527 / 0.531 | 0.35 / 0.28 / 0.37 | 4.94 / 4.19 / 3.72 | 54.8 / 60.4 / 58.4 | 0.894 / 0.584 |
| `spoof_screen_close_dark_P0` (fake part) | 1 409 | 7.5 / 16.4 | 0.412 / 0.128 / 0.270 | 0.45 / 0.23 / 0.32 | 3.34 / 0.68 / 1.36 | 37.1 / 9.3 / 15.5 | 0.854 / 0.155 |

**Rule of D100: "the flicker is the combined score at the line"** (reference 0.4 % within 0.10, under 10 %;
`walk_in_P1` 52.3 % and `lens_teal_weak_P0` 57.4 %, both 40 % or more). V2 carries more than half of the variance on
the reference, `walk_in_P1` and `lens_teal_weak_P0`; no model does on the two replays. On the two real units the
combined verdict flips more often than V2 alone: V1SE sits near 0.9, so the mean is at 0.5 when V2 is near 0.1, and
changes of V2 far below its own line move the mean across it. Their live frames are close to independent (P(live after
live) 0.893 against 0.826 and 0.725 against 0.703), while the replays' live frames come in runs (0.894 against 0.584,
0.854 against 0.155).

Part B. Within-clip contrast, units with at least 60 rows below 170 px and 60 at 170 px or more (9 of 21).
| unit | rows below / 170+ | combined live % below / 170+ | difference, points | flips per s below / 170+ | V1SE live % below / 170+ |
|---|---|---|---|---|---|
| `far_upright_P0` | 399 / 164 | 100.0 / 100.0 | 0.0 | 0.00 / 0.00 | 100.0 / 100.0 |
| `backlight_P0` | 171 / 62 | 100.0 / 100.0 | 0.0 | 0.00 / 0.00 | 98.8 / 100.0 |
| `accessories_P0` | 361 / 206 | 99.4 / 100.0 | -0.6 | 0.11 / 0.00 | 98.9 / 100.0 |
| `tilt_lamp_glasses_P0` | 280 / 119 | 99.6 / 81.5 | +18.1 | 0.04 / 1.83 | 99.6 / 32.8 |
| `tilt_lamp_noglasses_P0` | 285 / 116 | 99.3 / 97.4 | +1.9 | 0.11 / 0.52 | 100.0 / 59.5 |
| `tilt_nolamp_glasses_P0` | 279 / 122 | 95.0 / 96.7 | -1.7 | 0.29 / 0.58 | 94.6 / 96.7 |
| `tilt_nolamp_noglasses_P0` | 255 / 146 | 98.8 / 97.3 | +1.6 | 0.16 / 0.21 | 99.6 / 95.2 |
| `pose_grid_P0` | 218 / 236 | 100.0 / 100.0 | 0.0 | 0.00 / 0.00 | 100.0 / 100.0 |
| `far_upright_P1` | 549 / 313 | 99.6 / 97.1 | +2.5 | 0.10 / 0.77 | 100.0 / 99.7 |

**Rule of D100: "not"** (difference under 5 points in 8 qualifying units; one unit, `tilt_lamp_glasses_P0`, is 15 or
more points lower at 170 px and more with a higher flip rate). Not qualifying: the three units with every row at 170 px
or more (`real_cardigan_P0`, `real_nocardigan_P0`, `enroll_P1`), `swap_photo_P0` real part (31 / 81), `walk_in_P1`
(847 / 56) and the seven units with fewer than 60 rows at 170 px or more. Pooled by bin (report only, mixes units):
combined live 87.3, 86.3, 94.8, 79.2 and 92.4 % from 85 to 119 px up to 200 px and more; the dip at 170 to 199 px holds
the cardigan clips and the real part of `swap_photo_P0`, which have no smaller faces to compare with. Confounds: distance
changes the light on the face and the background in the crop; the within-clip contrast limits this but does not remove
it; the `4 V1SE` crop is capped from about 120 px (7zc), so 170 px is the cap of both crops, not of the first.

## 7zzzk. Why are real people judged not live? The frames in words (E60a) and region statistics (E60) (2026-12-29)

Method and rules: D104 (committed before any run). Private scripts `h36_e60.py` (E60, the note 2 counts and the
face-free sheets) and `h36_review.py`; E60 ran on stored rows in a container on one CPU (7 min 20 s; i5-4570, CPU only)
with no model run. The frames (three per clip at 10, 50 and 90 % of its duration, plus the event frames) stay in a
private folder outside git; this log holds words and numbers only.

**E60a, one row per clip** (fixed vocabulary of D104; "room W" is the room with a white wall, a black office chair and a
bed, "the window room" the room with a window and a radiator behind the chair). Numbers from E60 (medians): face
luma, face blown-out share (pixels at 250 or more), below-face luma.

| clip | session | top colour | top texture | neckline | directly below the face | beside the head | light sources | face lit | chin shadow | position against the control | glasses, accessories | other | face luma | blown % | below luma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `sweep_lossless` | S1 | black | cardigan or open front (striped, over a printed T-shirt) | open front | skin, then collar | wall with two bags, bed; bright | window (right edge) | evenly | soft | different (wide view of room W) | glasses | daylight; leans back, comes forward | 63.7 | 0.00 | 41.5 |
| `sweep_stream` | S1 | the same recording as `sweep_lossless`, stream compressed | | | | | | | | | | | 63.7 | 0.00 | 41.4 |
| `sweep_dim` | S1 | black | patterned (large print on the chest) | crew neck | skin, then top | wall with two bags, shelf; bright | unclear | evenly | soft | different (wide view of room W) | glasses | daylight | 81.3 | 0.40 | 50.6 |
| `sweep_tilt` | S1 | black | patterned (large print on the chest) | crew neck | skin, then top | wall with two bags, bed, shelf; bright | unclear | unclear | unclear | different (wide view of room W) | glasses | leans back, chin up | 72.4 | 0.00 | 55.1 |
| `far_upright_P0` | S2 | black | cardigan or open front (striped, over a printed T-shirt) | open front | skin, then collar | wall, bed with a blanket; bright | none visible | evenly | soft | shifted | glasses | daylight; rolls back | 70.0 | 0.00 | 40.4 |
| `pose_grid_P0` | S2 | black | cardigan or open front (striped, over a printed T-shirt) | open front | skin, then collar | wall, bed with a blanket; bright | none visible | evenly | soft | shifted | glasses | the enrolment clip; head turns | 67.9 | 0.00 | 35.7 |
| `accessories_P0` | S2 | black | cardigan or open front (striped, over a printed T-shirt) | open front | skin, then collar | wall, bed with a blanket; bright | none visible | evenly | soft | shifted | sunglasses, a beanie, a scarf | hands at the head | 69.6 | 0.00 | 40.3 |
| `tilt_lamp_glasses_P0` | S3 | teal | plain (print on the chest) | crew neck | skin, then top | wall, chair back, blanket; bright | none visible | unclear | soft | shifted (camera lower) | glasses | night; leans back | 71.0 | 0.00 | 61.8 |
| `tilt_lamp_noglasses_P0` | S3 | teal | plain (print on the chest) | crew neck | skin, then top | wall, chair back, blanket; bright | none visible | unclear | soft | shifted (camera lower) | none | night; leans back | 69.1 | 0.00 | 59.1 |
| `tilt_nolamp_glasses_P0` | S3 | teal | plain (print on the chest) | crew neck | skin, then top | wall, chair back, blanket; bright | none visible | unclear | soft | shifted (camera lower) | glasses | night; leans back | 57.2 | 0.00 | 53.4 |
| `tilt_nolamp_noglasses_P0` | S3 | teal | plain (print on the chest) | crew neck | skin, then top | wall, chair back, blanket; bright | none visible | unclear | soft | shifted (camera lower) | none | night; leans back | 64.2 | 0.00 | 54.2 |
| `far_upright_2_P0` | S3 | teal | plain (print on the chest) | crew neck | skin, then top | window (dark, night), radiator, shelf; medium | lights on the window, behind | unclear | unclear | different (the window room) | glasses | rolls back | 65.4 | 0.00 | 49.1 |
| `far_upright_3_backlight_P0` | S4 | black | patterned (large print on the chest) | crew neck | skin, then top | window (daylight); bright | window, behind | evenly (backlit) | unclear | different (the window room) | glasses | rolls back | 54.5 | 0.00 | 29.2 |
| `backlight_P0` | S4 | black | patterned (large print on the chest) | crew neck | skin, then top | window (daylight); bright | window, behind | evenly (backlit) | unclear | different (the window room) | glasses | | 59.5 | 0.00 | 35.8 |
| `tilt_backlight_P0` | S4 | black | patterned (large print on the chest) | crew neck | skin, then top | window (daylight); bright | window, behind | evenly (backlit) | unclear | different (the window room) | glasses | leans back | 53.5 | 0.00 | 32.6 |
| `swap_photo_P0`, real part | S5a | black | cardigan or open front (striped, over a printed T-shirt) | open front | skin, then collar | wall with a bag, blanket; bright | none visible | evenly | soft | shifted (as `lens_black_weak_P0`) | glasses | | 56.2 | 0.00 | 31.2 |
| `real_nocardigan_P0` | S5b | black | plain (print at the bottom edge) | crew neck | skin, then top | wall with a bag, chair back; bright | none visible | evenly | soft | shifted (as `lens_black_weak_P0`) | glasses | | 67.2 | 0.01 | 39.2 |
| `real_cardigan_P0` | S5b | black | cardigan or open front (striped, over the same T-shirt) | open front | skin, then collar | wall with a bag, chair back; bright | none visible | evenly | soft | shifted (as `lens_black_weak_P0`) | glasses | | 66.4 | 0.01 | 44.3 |
| `lens_black_centred_P0` (control) | S6 | black | plain (print at the bottom edge) | crew neck | skin, then top | wall, chair back; bright | none visible | evenly | soft | same | glasses | | 77.8 | 0.00 | 53.3 |
| `lens_black_weak_P0` | S6 | black | plain (print at the bottom edge) | crew neck | skin, then top | wall with a bag, chair back; bright | none visible | evenly | soft | shifted (chair right of centre, bag at the left) | glasses | | 68.6 | 0.03 | 38.9 |
| `lens_teal_weak_P0` | S6 | teal | plain (print on the chest) | crew neck | skin, then top | wall with a bag, chair back; bright | none visible | evenly | soft | shifted (as `lens_black_weak_P0`) | glasses | | 71.4 | 0.00 | 51.2 |
| `real_dark_P0` | S6 | black | cardigan or open front (striped, over a printed T-shirt) | open front | skin, then collar | wall; dark | none visible | evenly (dim) | unclear | same | glasses (reflections) | the room is dark | 32.4 | 0.00 | 9.8 |
| `enroll_P1` | S6 | grey | plain (hoodie with strings) | hood | skin, then hood | wall, chair back; bright | none visible | evenly | soft | same | none | | 44.0 | 0.00 | 60.0 |
| `far_upright_P1` | S6 | grey | plain (hoodie, print on the chest) | hood | skin, then hood | window (dark, night), radiator; medium | lights on the window, behind | unclear | unclear | different (the window room) | none | rolls back | 58.5 | 0.00 | 66.9 |
| `walk_in_P1` | S6 | grey | plain (hoodie with strings) | hood | skin, then hood | wall, chair back; bright | none visible | evenly | soft | same | none | walks in at 4 s, turns the head | 42.9 | 0.00 | 76.2 |
| `spoof_screen_fullframe_P0` (replay) | S4 | the screen fills the frame; it shows P0 in the striped cardigan in room W | | | | the screen's picture; bright | screen glow | evenly | unclear | different (a screen) | glasses (on the screen) | the device edge shows at the bottom | | | |
| `spoof_screen_close_dark_P0` (replay) | S6 | the screen is close to the camera; it shows P0 in the striped cardigan in room W | | | | the screen's picture; bright | screen glow | evenly | unclear | different (a screen) | glasses (on the screen) | the device edge shows at the top | | | |

**Check of my reading against the user's descriptions.** `lens_black_centred_P0` (black top, chair centred) and
`lens_teal_weak_P0` (the same room and light, a teal top, the chair where `lens_black_weak_P0` has it) agree. For P1
the grey hoodie agrees in all three clips, and `enroll_P1` and `walk_in_P1` are in the control's room, chair position
and light. **`far_upright_P1` does not agree:** it was recorded in the window room at night (window with lights behind
the chair, a radiator), the room of `far_upright_2_P0`, not the control's set-up. A result, not an error: P1 passes
V1SE in both rooms. Also from the frames: the "weak camera set-up" of `real_cardigan_P0` and `real_nocardigan_P0`
(S5b) and the real part of `swap_photo_P0` (S5a) is room W with the chair where `lens_black_weak_P0` has it, so it
is the lens clips' set-up two days earlier; and `real_dark_P0` is the control's position with the room dark. Light
sources are not visible in room W; the brightness of the room differs by session (daylight in S1 and S2, night in S3,
S5 and S6).

**Face-free sheets.** Three sheets (S1 and S2; S3 to S5; S6 and the replays), every stored box grown by 30 % and filled
black, two frames of `real_dark_P0` with no stored box blacked out whole. I looked at all three: no face is visible; a
neck, an ear or hair shows at a box edge in a few frames, and the replayed chin below the box in one frame of the
full-frame replay. They stay on the machine; the user decides whether to send them.

**E60, per unit** (stored per-model rows: P0 every 3rd face of 85 px or more, P1 and `real_dark_P0` every face;
`small_then_full` boxes; every row passed the check that the mean of the two stored model scores equals the stored
combined score within 1e-5; no row had a missing region). Sorted by the V1SE live share.

| unit | who | session | rows | width px | face luma | face spread | face edge % | below luma | below spread | below edge % | below saturation | beside luma | beside spread | beside edge % | V2 live % | V1SE live % | combined, all faces % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `real_nocardigan_P0` | P0 | S5b | 151 | 192 | 67.2 | 25.2 | 5.1 | 39.2 | 31.9 | 3.0 | 76.0 | 202.2 | 8.9 | 0.1 | 9.3 | 0.0 | 0.4 |
| `lens_black_centred_P0` | P0 | S6 | 151 | 198 | 77.8 | 26.1 | 6.4 | 53.3 | 47.1 | 2.8 | 73.5 | 218.9 | 8.4 | 0.0 | 58.3 | 0.0 | 2.4 |
| `lens_black_weak_P0` | P0 | S6 | 151 | 205 | 68.6 | 25.9 | 4.9 | 38.9 | 32.5 | 3.0 | 82.8 | 204.1 | 6.0 | 0.0 | 23.8 | 0.7 | 2.7 |
| `real_cardigan_P0` | P0 | S5b | 151 | 193 | 66.4 | 26.8 | 6.6 | 44.3 | 36.9 | 11.7 | 83.8 | 199.7 | 7.4 | 0.0 | 33.8 | 26.5 | 29.7 |
| `swap_photo_P0`, real part | P0 | S5a | 120 | 172 | 56.2 | 21.1 | 5.9 | 31.2 | 20.9 | 5.3 | 88.9 | 186.1 | 7.2 | 0.0 | 60.8 | 29.2 | 51.7 |
| `sweep_tilt` | P0 | S1 | 601 | 118 | 72.4 | 30.0 | 9.3 | 55.1 | 45.9 | 7.9 | 80.7 | 173.9 | 57.6 | 4.7 | 8.0 | 42.1 | 17.3 |
| `tilt_lamp_glasses_P0` | P0 | S3 | 401 | 139 | 71.0 | 31.6 | 9.4 | 61.8 | 26.1 | 3.5 | 143.0 | 190.0 | 12.0 | 0.6 | 94.8 | 79.8 | 94.3 |
| `sweep_dim` | P0 | S1 | 540 | 126 | 81.3 | 42.4 | 12.4 | 50.6 | 38.0 | 6.8 | 62.4 | 182.8 | 56.0 | 3.8 | 55.6 | 80.0 | 72.2 |
| `tilt_lamp_noglasses_P0` | P0 | S3 | 401 | 133 | 69.1 | 34.6 | 7.1 | 59.1 | 26.1 | 4.3 | 148.9 | 181.9 | 12.8 | 0.3 | 88.0 | 88.3 | 99.1 |
| `tilt_nolamp_glasses_P0` | P0 | S3 | 401 | 132 | 57.2 | 31.7 | 9.2 | 53.4 | 29.4 | 4.0 | 136.9 | 170.9 | 35.9 | 1.2 | 95.8 | 95.3 | 96.0 |
| `walk_in_P1` | P1 | S6 | 1072 | 137 | 42.9 | 18.3 | 1.3 | 76.2 | 38.7 | 3.9 | 35.3 | 186.7 | 15.9 | 0.1 | 30.3 | 96.1 | 80.2 |
| `backlight_P0` | P0 | S4 | 241 | 134 | 59.5 | 16.6 | 2.8 | 35.8 | 33.1 | 2.9 | 105.4 | 154.0 | 40.0 | 4.3 | 100.0 | 97.5 | 99.9 |
| `tilt_nolamp_noglasses_P0` | P0 | S3 | 401 | 149 | 64.2 | 36.7 | 6.8 | 54.2 | 30.7 | 3.7 | 135.8 | 192.9 | 12.9 | 0.0 | 91.3 | 98.0 | 98.6 |
| `lens_teal_weak_P0` | P0 | S6 | 151 | 198 | 71.4 | 23.4 | 5.7 | 51.2 | 30.5 | 2.2 | 136.2 | 206.1 | 5.8 | 0.0 | 23.8 | 98.7 | 70.3 |
| `accessories_P0` | P0 | S2 | 598 | 166 | 69.6 | 32.0 | 6.0 | 40.3 | 32.2 | 8.0 | 76.6 | 217.8 | 13.4 | 0.0 | 98.5 | 99.2 | 99.4 |
| `tilt_backlight_P0` | P0 | S4 | 368 | 110 | 53.5 | 12.9 | 1.0 | 32.6 | 20.9 | 5.2 | 103.2 | 151.0 | 56.1 | 8.0 | 97.3 | 99.2 | 99.9 |
| `real_dark_P0` | P0 | S6 | 402 | 192 | 32.4 | 23.1 | 3.3 | 9.8 | 14.3 | 2.3 | 179.8 | 54.9 | 11.0 | 0.3 | 100.0 | 99.5 | 100.0 |
| `sweep_stream` | P0 | S1 | 589 | 109 | 63.7 | 26.5 | 8.0 | 41.4 | 29.3 | 8.2 | 71.8 | 153.1 | 59.8 | 7.4 | 54.8 | 99.8 | 97.9 |
| `sweep_lossless` | P0 | S1 | 596 | 108 | 63.7 | 26.5 | 8.2 | 41.5 | 29.2 | 8.4 | 77.1 | 153.4 | 59.8 | 7.5 | 46.5 | 99.8 | 96.1 |
| `far_upright_P1` | P1 | S6 | 862 | 126 | 58.5 | 19.7 | 3.2 | 66.9 | 29.7 | 3.7 | 37.9 | 171.8 | 56.6 | 6.1 | 91.2 | 99.9 | 98.7 |
| `far_upright_P0` | P0 | S2 | 563 | 130 | 70.0 | 34.1 | 9.9 | 40.4 | 34.2 | 8.1 | 87.2 | 215.5 | 18.2 | 0.0 | 94.0 | 100.0 | 100.0 |
| `far_upright_2_P0` | P0 | S3 | 246 | 96 | 65.4 | 22.4 | 9.7 | 49.1 | 25.3 | 3.2 | 130.3 | 135.4 | 59.0 | 11.5 | 45.1 | 100.0 | 96.2 |
| `far_upright_3_backlight_P0` | P0 | S4 | 411 | 107 | 54.5 | 13.8 | 3.4 | 29.2 | 22.6 | 3.7 | 110.6 | 151.5 | 54.1 | 7.5 | 100.0 | 100.0 | 100.0 |
| `pose_grid_P0` | P0 | S2 | 546 | 167 | 67.9 | 30.7 | 8.7 | 35.7 | 23.9 | 8.3 | 82.6 | 203.5 | 10.6 | 0.0 | 96.2 | 100.0 | 99.8 |
| `enroll_P1` | P1 | S6 | 151 | 201 | 44.0 | 18.6 | 1.5 | 60.0 | 32.6 | 1.2 | 45.6 | 186.1 | 10.9 | 0.1 | 96.7 | 100.0 | 100.0 |

**E60, Spearman across units** (rho over the 25 units with a permutation p, 10 000 permutations, seed 0, for information; within the four S6 P0 units; the three lens clips and the 24 units without `sweep_stream` as report).

| feature | V1SE: rho 25 | p | rho S6 (4) | rho lens (3) | rho 24 | V2: rho 25 | p | rho S6 (4) |
|---|---|---|---|---|---|---|---|---|
| face luma | -0.38 | 0.057 | -0.80 | -0.50 | -0.38 | -0.41 | 0.043 | -0.32 |
| face spread | -0.21 | 0.303 | -1.00 | -1.00 | -0.23 | -0.13 | 0.531 | -0.32 |
| face edge density | -0.03 | 0.899 | -0.80 | -0.50 | -0.07 | -0.24 | 0.245 | -0.32 |
| below luma | -0.13 | 0.528 | -0.80 | -0.50 | -0.13 | -0.34 | 0.099 | -0.32 |
| below spread | -0.40 | 0.051 | -1.00 | -1.00 | -0.40 | -0.42 | 0.041 | -0.32 |
| below edge density | +0.10 | 0.644 | -0.60 | -0.50 | +0.05 | -0.10 | 0.619 | -0.11 |
| beside luma | -0.37 | 0.071 | -0.80 | -0.50 | -0.34 | -0.26 | 0.212 | -0.32 |
| beside spread | +0.46 | 0.023 | +0.20 | -1.00 | +0.44 | +0.11 | 0.600 | +0.95 |
| beside edge density | +0.35 | 0.087 | +0.77 | n/a | +0.32 | +0.13 | 0.548 | +0.82 |
| below saturation (report) | +0.01 | 0.964 | +1.00 | +1.00 | +0.07 | +0.31 | 0.128 | +0.32 |
| face blown-out share (report) | -0.53 | 0.004 | -0.26 | +0.00 | -0.53 | -0.45 | 0.022 | -0.54 |

`n/a`: all three lens clips have the same beside-head edge density (0.0 %), so no rank exists.

- **R1: no feature predicts V1SE.** None reaches |rho| 0.6 across the 25 units (largest: beside-head spread +0.46; of
  the report features, the face blown-out share -0.53, from medians that are 0 in 23 units). Within the four S6 P0 units
  several features reach |rho| 0.8 to 1.0, but at n = 4 that is not a result, and none of them holds across the 25.
  No feature is "session, not top" either.
- **R2: no feature meets the rule for V2**, so no region drives the two models in opposite directions.
- **R3: "not".** E28 (D39) found no link with the brightness of the ring around the face, E54 (D85) that a camera-sized
  colour drift does not move V2, E44b (D77) no luma dependence of V2 shared by both people. Here the face blown-out
  share is 0.00 to 0.03 % in all six clips of the comparison (no difference of 1 point), and the face luma of the black
  tops (68.6, 77.8) overlaps teal and grey (71.4; 44.0, 58.5, 42.9), factor 1.35; it is not in the top two features.
- **R4: "no region statistic tested explains V1SE across these units"**; the clothing series decides.
- Confounds: the person (P1 against P0), the session and the room (E60a), and the black-top lens clips are 2 of 25.

**Report only, read after the run (not a result).** Face width was not one of the nine features. Across the 25 units
it gives rho -0.44 against V1SE (not 0.6 either). But at 170 px and more (7 units with P0, one with P1), V1SE fails
(0.0 to 29.2 %) on exactly the five units with a black top, with or without the striped cardigan, in room W (all at night or in the
evening), and passes (98.7 to 100 %) on the teal top, the grey hoodie and the cardigan in the dark room. Below
170 px only `sweep_tilt` fails V1SE (42.1 %), and there V2 fails more (8.0 %). So the black-top failure is seen only on
close faces in room W, where both crops are capped by the frame height (7zp).
The clothing series keeps the distance of the control, so it tests the top at that distance; it does not test
distance.

**D100 note 2** (same run). `walk_in_P1` 4 to 17 s: A2 has 390 faces and 389 pairs of consecutive frames and divides by
the span, 12.97 s; E58 has 363 rows with the name and 362 pairs at most 1.0 s apart and divides by their summed time,
also 12.97 s. Both count 38 V2 flips and 64 combined flips. The 27 rows A2 has and E58 does not are all not live under
both verdicts; they form 6 runs of 1 to 10 frames (one row alone), and each run touches at least one not-live row with
the name, so leaving it out removes no flip, and no gap across a run is over 1.0 s.

## 7zzzl. Is it the top, or the top at a close distance? (E61, E61b, E62, 2026-12-30)

Method and rules: [D105](../decisions.md#d105-is-it-the-top-or-the-top-at-a-close-distance-e61-e61b-and-e62-offline-the-frozen-reading-of-the-rollback-clips-and-of-black_top_dim_p0-method-fixed-2026-12-30-before-any-run-or-new-clip-rules-by-the-reviewer-handoffs-37-and-37a), fixed and committed before any run. Private scripts `h37_e61.py` (stored
rows, no model, one CPU) and `h37_e62.py` (re-scored, two CPUs, 79 s for the three clips, i5-4570, CPU only). No new
clip was looked at. Numbers only.

**E61, room W, exact permutation AUC.** 18 units (the room W units of E60a, without `far_upright_P1`, `real_dark_P0`
and `sweep_stream`); L = 5 units with V1SE live under 30 % (the three black T-shirt clips and the two cardigan units of
the same set-up), H = 12 units with 75 % or more; `sweep_tilt` (42.1 %) in neither. AUC = share of (L, H) pairs with the
L value above, ties half; p exact over 6188 assignments. **E61b**, the 10 close-face units (median width 165 px or more):
the same L against H = `lens_teal_weak_P0`, `enroll_P1`, `real_dark_P0`, `pose_grid_P0`, `accessories_P0`; p exact over
252 assignments.

| feature | E61 AUC | E61 p | E61b AUC | E61b p |
|---|---|---|---|---|
| face mean luma | 0.483 | 0.96 | 0.560 | 0.84 |
| face luma spread | 0.250 | 0.13 | 0.520 | 1.00 |
| face edge density | 0.250 | 0.13 | 0.600 | 0.69 |
| below-face mean luma | 0.200 | 0.064 | 0.480 | 1.00 |
| below-face luma spread | 0.617 | 0.51 | 0.720 | 0.31 |
| below-face edge density | 0.417 | 0.65 | 0.680 | 0.42 |
| beside-head mean luma | 0.683 | 0.28 | 0.520 | 1.00 |
| beside-head luma spread | 0.083 | 0.0061 | 0.200 | 0.15 |
| beside-head edge density | 0.267 | 0.13 | 0.360 | 0.44 |
| below-face saturation | 0.417 | 0.65 | 0.440 | 0.84 |
| face blown-out share | 0.733 | 0.053 | 0.800 | 0.17 |
| median face width | 0.875 | 0.014 | 0.640 | 0.51 |
| share of the V1SE crop below the face box | 0.333 | 0.32 | 0.280 | 0.31 |

- **E61: "no tested feature separates the clusters"** (the rule needs AUC 0.95 or more, or 0.05 or less, with p at most
  0.01). The nearest: beside-head spread (AUC 0.083, p 0.006; `lens_teal_weak_P0` at 5.8 lies below every L unit, 6.0 to
  8.9) and face width (0.875, p 0.014; `lens_teal_weak_P0` 198 and `enroll_P1` 201 px are as wide as L, 172 to 205).
  Neither is picked.
- **E61b: "no tested feature separates the close-face units"** (the rule needs AUC 1.0 or 0.0). Beside-head luma, the
  (R) statistic: L 186.1 to 218.9; H `lens_teal_weak_P0` 206.1, `enroll_P1` 186.1, `real_dark_P0` 54.9, `pose_grid_P0`
  203.5, `accessories_P0` 217.8. The dark room is the only low value; the bright wall alone does not separate.
- Report only: the V1SE crop is capped in every close unit (median effective scale 2.12 to 2.89 against 4), and the
  share of the crop below the face box is 26.5 to 43.5 % in H and 32.1 to 40.2 % in L: the capped crop does not hold
  more below-face area in the failing units. The blown-out shares behind the AUC of 0.73 and 0.80 are all under 0.05 %.
- Confounds: L is one person in one room and camera over two sessions; units come from few sessions; 13 features at
  p 0.01 give about 0.13 spurious passes in E61 and about one chance in ten of a perfect split in E61b.

**E62, the whole frame scaled about the face centre** (first 3 s, 90 frames each, borders replicated, re-detected with
`small_then_full` at 0.6, largest face of 85 px or more, both models; all 90 frames kept a face of 85 px or more at every scale).

| clip | scale | faces | median width px | V1SE live % | V2 live % | combined live % |
|---|---|---|---|---|---|---|
| `lens_black_centred_P0` | 1.0 | 90 | 199 | 0.0 | 75.6 | 8.9 |
| | 0.75 | 90 | 148 | 100.0 | 98.9 | 98.9 |
| | 0.6 | 90 | 122 | 100.0 | 98.9 | 100.0 |
| | 0.5 | 90 | 102 | 100.0 | 91.1 | 100.0 |
| `lens_black_weak_P0` | 1.0 | 90 | 213 | 2.2 | 18.9 | 2.2 |
| | 0.75 | 90 | 156 | 100.0 | 100.0 | 100.0 |
| | 0.6 | 90 | 122 | 100.0 | 91.1 | 100.0 |
| | 0.5 | 90 | 104 | 100.0 | 74.4 | 100.0 |
| `lens_teal_weak_P0` (reference) | 1.0 | 90 | 203 | 100.0 | 38.9 | 82.2 |
| | 0.75 | 90 | 148 | 100.0 | 96.7 | 100.0 |
| | 0.6 | 90 | 122 | 100.0 | 80.0 | 100.0 |
| | 0.5 | 90 | 99 | 100.0 | 57.8 | 100.0 |

- Control: scale 1.0 gives exactly the stored E44 values of the same frames in all three clips (V1SE 0.0, 2.2, 100.0 %;
  combined 8.9, 2.2, 82.2 %). Reference: the teal clip's V1SE stays at 100 %.
- Qualifying scales (median width 85 to 130 px): 0.6 and 0.5 in both black clips; V1SE 100 % at both. **E62 rule:
  "consistent with distance".** The step lies between scale 1.0 and 0.75: V1SE goes from 0 to 2 % to 100 % when the face
  shrinks from about 200 to about 150 px.

**Replay check, report only** (added to D105 after the E62 run and before this check; the same scales and detector on
the fake parts of the two stored replays, 3 s each).

| replay | scale | faces | median width px | V1SE live % | V2 live % | combined live % |
|---|---|---|---|---|---|---|
| `spoof_screen_close_dark_P0` 3 to 6 s | 1.0 | 90 | 225 | 41.1 | 45.6 | 37.8 |
| | 0.75 | 90 | 174 | 53.3 | 81.1 | 71.1 |
| | 0.6 | 90 | 139 | 97.8 | 66.7 | 78.9 |
| | 0.5 | 90 | 118 | 100.0 | 70.0 | 97.8 |
| `spoof_screen_fullframe_P0` 4 to 7 s | 1.0 | 90 | 211 | 80.0 | 36.7 | 62.2 |
| | 0.75 | 89 | 145 | 61.8 | 23.6 | 33.7 |
| | 0.6 | 90 | 122 | 86.7 | 30.0 | 57.8 |
| | 0.5 | 90 | 97 | 90.0 | 25.6 | 56.7 |

- The close replay rises with the scale as the real black clips do (V1SE 41.1 to 100 %, combined 37.8 to 97.8 %); the
  full-frame replay moves less and not in one direction. By the reading fixed beforehand, E62 reads as **"the scaled
  frame, not only the distance"**: a smaller face in this synthetic frame makes V1SE say live for a real face and for one
  replay alike. A distance hint that lifts real black-top users would, on this evidence, also lift a screen replay held
  farther away; no distance advice is given from E62 (D59, E26).
- What the scaling does not copy: the real optics, sharpness and noise of a farther face (E57 Part B: sharpness moves
  V2), the light falling off with distance, and the replicated border that fills the outer part of the frame and of the
  large V1SE crop. It predicts that the rollback clips will pass V1SE below about 150 px; it does not replace them.

## 7zzzm. The replay at the same width (E63, E64) and the six clips of 2026-12-30 (2026-12-30)

Method and rules: [D106](../decisions.md#d106-the-replay-at-the-same-width-e63-e64-offline-the-frozen-reading-of-replay_black_top_rollback_p0-the-joint-table-the-six-clips-of-2026-12-30-and-the-p1-session-method-fixed-2026-12-30-before-any-run-or-new-clip-is-looked-at-rules-by-the-reviewer-handoffs-38-and-38a), committed before any run and before any of the six clips was looked at.
Private scripts `h38_e63.py`, `h38_e64.py`, `h38_clips.py`. Numbers only.

**E63, stored screen replays by face width** (fake parts, `small_then_full` boxes, faces of 85 px or more, per-model
scores stored by E44b, no model run; 47 s on one CPU, i5-4570, CPU only). Bins with fewer than 60 rows are counted, not
read.

| replay | bin px | rows | V1SE live % | V2 live % | combined live % | mean face luma | login share % (report) |
|---|---|---|---|---|---|---|---|
| `spoof_screen_close_P0` | 85 to 119 | 73 | 0.0 | 1.4 | 0.0 | 144.0 | 0.0 |
| | 120 to 149 | 72 | 0.0 | 0.0 | 0.0 | 107.7 | 0.0 |
| | 150 to 169 | 245 | 0.0 | 0.8 | 0.0 | 101.7 | 0.0 |
| | 170 and more | 182 | 1.6 | 9.3 | 1.6 | 107.6 | 0.0 |
| `spoof_screen_P0` | 85 to 119 | 48 (under 60) | | | | | |
| `spoof_screen_fullframe_P0` | 120 to 149 | 45 (under 60) | | | | | |
| | 150 to 169 | 97 | 56.7 | 52.6 | 55.7 | 122.9 | 88.0 |
| | 170 and more | 938 | 59.2 | 53.0 | 56.7 | 125.6 | 100.0 |
| `spoof_screen_close_dark_P0` | 170 and more | 1411 | 9.3 | 37.1 | 15.5 | 78.5 | 100.0 |

- Eligible units (60 rows below 150 px and 60 at 170 px and more): only `spoof_screen_close_P0` (difference -1.6 points).
  **E63 rule: "no power".** The stored replays do not cover small widths: the full-frame and close dark replays have 45 and
  0 rows below 150 px. Pooled rows below 150 px that exist: `spoof_screen_P0` 48 rows, combined 35.4 %;
  `spoof_screen_fullframe_P0` 45 rows, combined 100.0 % (both under 60, not read).
- Photos, report only: `spoof_photo_P0` (25, 7, 3, 388 rows by bin) and `swap_photo_P0` (0, 7, 430, 151) are combined live
  in at most 0.5 % of rows in any bin; `spoof_photo_brightness_P0` has one row of 85 px or more.
- Confounds: a screen at another distance also changes moire, glare and the screen's share of the frame; the widths in one
  clip come from hand movement.

**E63 Part C, report only, no recommendation.** A face under `min_liveness_face_px` is dropped before the vote
(`evaluation.votes`, `is_too_far`), as the node does. Real units: login share of the own name by 200 draws at 4.8 fps
(shipped vote, `small` rows). Replays: rows kept (`small_then_full`, largest face) and the combined live share of those
rows.

| gate px | real units under 95 % | which, beyond the 8 at 85 px | replays: rows kept, combined live % (close, screen, full-frame, close dark) |
|---|---|---|---|
| 85 (shipped) | 8 of 25 | none (the known 8: `sweep_tilt`, the two cardigan-set-up units, the swap real part, the three lens clips, `real_dark_P0`) | 572, 0.5; 48, 35.4; 1080, 58.4; 1411, 15.5 |
| 100 | 8 of 25 | none | 561, 0.5; 0; 1080, 58.4; 1411, 15.5 |
| 120 | 8 of 25 | none | 499, 0.6; 0; 1080, 58.4; 1411, 15.5 |
| 150 | 11 of 25 | `sweep_dim` 81.5 %, `far_upright_2_P0` 0.0 %, `walk_in_P1` 6.5 % | 427, 0.7; 0; 1035, 56.6; 1411, 15.5 |

A gate up to 120 px changes no real unit and removes only `spoof_screen_P0` (48 rows at about 89 px) from the replays;
the two replays the shipped vote logs (full-frame and close dark) have 45 and 0 rows under 150 px and keep at least 1035 rows at every gate up to 150 px.

**E64, the context in the V1SE crop at a fixed face size** (stored `small_then_full` boxes, the E62 windows, 90 rows each,
V2 unchanged, V1SE input built as the code builds it; the re-built default input gives the code's V1SE score within 4e-6
on every row; 90 s on two CPUs).

| unit | default (eff. scale) | A2.0 | A1.5 | B4.0 | B3.2 | K4.0 (report) | K3.2 (report) |
|---|---|---|---|---|---|---|---|
| `lens_black_centred_P0` V1SE / combined | 0.0 / 8.9 (2.37) | 8.9 / 40.0 | 2.2 / 23.3 | **100 / 100** | 77.8 / 86.7 | 0.0 / 0.0 | 7.8 / 22.2 |
| `lens_black_weak_P0` | 2.2 / 2.2 (2.05) | 0.0 / 0.0 | 94.4 / 81.1 | **100 / 100** | 100 / 100 | 0.0 / 0.0 | 0.0 / 0.0 |
| `lens_teal_weak_P0` (reference) | 100 / 82.2 (2.31) | 94.4 / 77.8 | 7.8 / 11.1 | 100 / 100 | 100 / 96.7 | 0.0 / 0.0 | 0.0 / 0.0 |
| `spoof_screen_close_dark_P0` 3 to 6 s | 41.1 / 37.8 (2.00) | 53.3 / 45.6 | 8.9 / 14.4 | 100 / **71.1** | 100 / **72.2** | 3.3 / 5.6 | 0.0 / 1.1 |
| `spoof_screen_fullframe_P0` 4 to 7 s | 80.0 / 62.2 (2.22) | 81.1 / 57.8 | 40.0 / 43.3 | 95.6 / 78.9 | 68.9 / 58.9 | 0.0 / 0.0 | 0.0 / 0.0 |

- Control: the default reproduces E62 at scale 1.0 exactly (0.0, 2.2, 100.0, 41.1, 80.0 %). Valid settings (teal V1SE 90 %
  or more): A2.0, B4.0, B3.2; **A1.5 is dropped** (teal 7.8 %).
- Lifting settings: B4.0 and B3.2. At both, the close dark replay's combined share is 33.3 and 34.4 points above its
  default. **E64 rule: "crop context lifts both".**
- What the arms show beyond the rule: a tighter valid crop (A2.0) does not lift the black clips; an unclamped crop filled
  with replicated border lifts everything, real and replay; the same unclamped crop filled with black lifts nothing and
  breaks the teal reference too. So the lift comes from what fills the outer part of the crop (smeared copies of the
  frame's edge rows), not from "more of the real scene". E62's shrink filled the frame the same way, so E62 and E64 point
  at the same input artefact, not at distance.

**The six clips of 2026-12-30.** `ffprobe`: all 640 by 480 at 30 fps, `libx264`; the rollback clips 751 frames (25.0 s),
the others 451 (15.0 s). `eval_clip run` on every frame with `small` and `full` (the enrolled P0 face set, read-only);
per-model scores on the `small_then_full` boxes, every frame, largest face of 85 px or more (every frame of every clip has
one); the code's combined score was reproduced on every row (0 failures). Each clip shows only P0.

E60a (frames at 1.5, 7.5, 13.5 s; rollback clips at 2.5, 5.0, 12.5, 17.0, 22.5 s; private): room W, white wall bright,
the black office chair centred, no light source visible, face lit evenly, glasses, as in the control. Tops: the rollback
clips the black T-shirt with its print, no cardigan; `top_light_plain_P0` a plain white crew-neck T-shirt;
`top_dark_textured_P0` a dark navy T-shirt with light blue horizontal stripes and a collar; `black_top_white_towel_P0` a
light yellow towel over both shoulders with the black T-shirt visible at the centre below the chin;
`black_top_patterned_cloth_P0` the striped T-shirt draped round the neck and shoulders, the black T-shirt at the centre.
All agree with the user's words. Neither cloth covers the region directly below the chin.

| clip | rows | median width | centre x, y | V1SE live % | V2 live % | combined live % | face luma | combined flips per s | login share % (report) |
|---|---|---|---|---|---|---|---|---|---|
| control `lens_black_centred_P0` (stored, 2026-12-17) | 451 | 198 | 340, 188 | 0.0 | 60.5 | 2.4 | 77.8 (E60) | | 0.0 |
| `black_top_rollback_P0` | 751 | 150 | 334, 237 | 71.4 | 77.6 | 80.7 | 63.5 | 5.60 | 100.0 |
| `black_top_rollback_b_P0` | 751 | 150 | 334, 234 | 94.3 | 94.5 | 96.8 | 61.5 | 1.20 | 100.0 |
| `top_light_plain_P0` | 451 | 215 | 348, 226 | 100.0 | 100.0 | 100.0 | 60.0 | 0.00 | 96.5 |
| `top_dark_textured_P0` | 451 | 198 | 352, 240 | 92.2 | 2.2 | 37.9 | 61.6 | 13.20 | 0.5 |
| `black_top_white_towel_P0` | 451 | 195 | 342, 228 | 100.0 | 100.0 | 100.0 | 61.0 | 0.00 | 100.0 |
| `black_top_patterned_cloth_P0` | 451 | 214 | 348, 226 | 95.8 | 20.6 | 63.9 | 66.4 | 11.40 | 0.0 |

The rollback takes at the control's distance (report only): first 5 s, `black_top_rollback_P0` 192 px, V1SE 64.7 %,
combined 68.0 %; `black_top_rollback_b_P0` 215 px, V1SE 98.0 %, combined 98.7 %; both with the face centre at y 232.

**Set-up control (D104): every one of the six clips is "not comparable"** to the control: width and x are within 10 % of
the control's box width (19.8 px) in all six (for the rollback takes on their first 5 s), but the face centre is 38 to 52 px lower in the frame (y 226 to 240 against 188). The camera or the chair height differs from
2026-12-17.

**Rollback clips by D105** (bins with at least 60 rows):

| clip | bin px | rows | V1SE live % | V2 live % | combined live % | face luma | flips per s |
|---|---|---|---|---|---|---|---|
| `black_top_rollback_P0` | 85 to 119 | 205 | 99.5 | 90.7 | 99.0 | 56.9 | 0.59 |
| | 120 to 149 | 162 | 66.7 | 98.8 | 97.5 | 58.8 | 1.30 |
| | 150 to 169 | 85 | 65.9 | 94.1 | 94.1 | 64.2 | 3.09 |
| | 170 and more | 299 | 56.2 | 52.5 | 55.2 | 70.4 | 11.72 |
| `black_top_rollback_b_P0` | 85 to 119 | 124 | 100.0 | 100.0 | 100.0 | 57.7 | 0.00 |
| | 120 to 149 | 250 | 98.8 | 96.0 | 99.2 | 58.9 | 0.41 |
| | 150 to 169 | 73 | 83.6 | 94.5 | 98.6 | 62.8 | 0.79 |
| | 170 and more | 304 | 90.8 | 91.1 | 93.1 | 64.9 | 2.23 |

- **Rule: "in between".** Both clips have V1SE at 50 % or more below 150 px, but the 170 and more bin is at 56.2 and 90.8 %,
  not at most 20 %; neither clip fails at every distance. No clip lacks power.
- Crossing width: V1SE is at 50 % or more from the first 30 rows on (192 and 214 px), so there is no crossing; the
  black top passes at the control's distance in this session.
- Exposure, report only: face luma rises with width in both clips and V1SE falls with it (Spearman over the four bins
  -1.00 and -0.80; the rule is "at most -0.8", so the exposure alternative is not excluded in either clip; the script's
  printout missed the second because the value sits on the limit). In a rollback, luma and width move together, so the
  clip cannot separate them.

**C1 to C4 (D104)**, against the control's whole clip (combined 2.4 %): C1 `top_light_plain_P0` +97.6 points, V1SE 100 %;
C2 `top_dark_textured_P0` +35.5, 92.2 %; C3 `black_top_white_towel_P0` +97.6, 100 %; `black_top_patterned_cloth_P0`
+61.4, 95.8 %. By the numbers all four meet their rule, but **all four are "not comparable"** by the set-up control, and in
the same session the black T-shirt alone passes V1SE at the same distance (64.7 and 98.0 %), so none of them can show
that its top lifts V1SE. C4: no clip. The reading table of D104 is not applied.

Read after the run, not a rule: in this session V1SE passes on every top; what differs between the tops is **V2**. The two
clips with horizontal stripes on the chest (the striped T-shirt worn, and draped) give V2 2.2 and 20.6 % and are logged in
0.5 and 0.0 % of draws, while white, the towel and the black top give V2 94 to 100 % and are logged in 96.5 to 100 %.

## 7zzzn. The borderline and the stripes (E65, E66, the V1SE crop at close range) (2026-12-31)

Method and rules: [D107](../decisions.md#d107-the-borderline-and-the-stripes-e65-e66-offline-the-v1se-crop-at-close-range-the-frozen-readings-of-the-same-day-control-pair-the-stripe-clips-and-the-p1-stripe-clip-method-fixed-2026-12-31-before-any-run-or-new-clip-is-looked-at-rules-by-the-reviewer-handoff-39).
Private scripts `h39_e65.py`, `h39_e66.py`. Numbers only.

**The V1SE and V2 crops at close range, from the code** (`to_model_frame` and `expanded_crop_box`; box height equal to
the width; no run). Share of the 360 by 480 model frame, width x height:

| face width px | V1SE effective scale | V1SE crop | V2 effective scale | V2 crop |
|---|---|---|---|---|
| 150 | 3.19 | 74.5 % x 99.8 % | 2.70 | 63.0 % x 84.4 % |
| 170 | 2.82 | 74.4 % x 99.8 % | 2.70 | 71.2 % x 95.6 % |
| 200 | 2.40 | 74.5 % x 99.8 % | 2.40 | 74.5 % x 99.8 % |
| 215 | 2.23 | 74.3 % x 99.8 % | 2.23 | 74.3 % x 99.8 % |

With the box 1.1 times as high as wide (the stored close boxes are 1.015 to 1.102): 67.4 to 67.7 % x 99.8 % for both from
170 px; V2 63.0 % x 92.8 % at 150 px.

**E65, striped against plain units of one session and set-up** (stored per-model rows, no model run, not timed). Faces:
every frame with a `small_then_full` face of 85 px or more; V2 rows: the stored per-model rows (every 3rd face for the old
units, every frame for 2026-12-30).

| pair | session | striped unit: faces, width px, V2 rows, V2 live %, login % | plain unit: the same | V2 striped minus plain |
|---|---|---|---|---|
| E1 | S5b | `real_cardigan_P0`: 451, 193, 151, 33.8, 0.0 | `real_nocardigan_P0`: 451, 192, 151, 9.3, 0.0 | +24.5 |
| E2 | S1 | `sweep_lossless`: 1787, 109, 596, 46.5, 100.0 | `sweep_dim`: 1620, 126, 540, 55.6, 100.0 | -9.1 |
| E3 | 2026-12-30 | `black_top_patterned_cloth_P0`: 451, 214, 451, 20.6, 0.0 | `top_light_plain_P0`: 451, 215, 451, 100.0, 96.5 | -79.4 |
| E4 | 2026-12-30 | `top_dark_textured_P0`: 451, 198, 451, 2.2, 0.5 | `black_top_white_towel_P0`: 451, 195, 451, 100.0, 100.0 | -97.8 |
| R1, report only | S1 | `sweep_lossless` as above | `sweep_tilt`: 1801, 116, 601, 8.0, 0.5 | +38.5 |
| R2, report only | S5a and S5b | `swap_photo_P0` real part: 358, 172, 120, 60.8, 1.5 | `real_nocardigan_P0` as above | +51.6 |

All four pairs qualify; two (E3, E4, one session) lower V2 by 30 points or more, none raises it by 30 or more, and E1 and
E2 differ by 15 points or more. **Rule: "in between".** The open striped cardigan does not lower V2 against the black
T-shirt of its own session (E1 +24.5, E2 -9.1).

**E66, the band below the face blurred** (V2 at 2.7 re-scored by the code path on the original frame; frames before
15.0 s with a face of 85 px or more; replays in their E64 windows; 3 min 9 s wall time on two CPUs, i5-4570, CPU only).
The band runs from 5 % of the box height below the box to the bottom of the frame, full width; no band was empty.

| clip | role | rows | band, median share of frame height % | V2 live % default | blur (sigma 8) | flat mean colour (report only) |
|---|---|---|---|---|---|---|
| `top_dark_textured_P0` | striped | 450 | 27 | 2.2 | 11.6 | 84.2 |
| `black_top_patterned_cloth_P0` | striped | 450 | 26 | 20.7 | 80.2 | 100.0 |
| `top_light_plain_P0` | validity | 450 | 26 | 100.0 | 98.9 | 100.0 |
| `black_top_white_towel_P0` | validity | 450 | 30 | 100.0 | 100.0 | 100.0 |
| `black_top_rollback_b_P0` (first 15 s) | validity | 450 | 27 | 92.2 | **88.4** | 100.0 |
| `spoof_screen_fullframe_P0` 4.0 to 7.0 s | replay | 90 | 33 | 36.7 | 22.2 | 53.3 |
| `spoof_screen_close_dark_P0` 3.0 to 6.0 s | replay | 90 | 15 | 45.6 | 36.7 | 40.0 |

Control holds (the default equals D106 within 1 point; 20.7 against 20.6 % because the first 15.0 s has 450 of the 451
frames). Validity fails: the blur takes `black_top_rollback_b_P0` from 92.2 to 88.4 %, under 90 %. The replays fall under
the blur (-14.4 and -8.9 points). **Rule: "void, the blur breaks V2".** Not read: under the blur the two striped clips
move apart (11.6 and 80.2 %); the flat fill lifts both (84.2 and 100 %) and every plain clip to 100 %, and also the full-frame
replay by 16.6 points.

## 7zzzo. The same-day control pair and the stripe repeat (Sets A and B) (2026-12-31)

Method and rules: [D108](../decisions.md#d108-the-same-day-control-pair-and-the-stripe-repeat-sets-a-and-b-of-d107-a-light-deviation-stated-before-any-clip-is-looked-at-method-fixed-2026-12-31-rules-by-the-reviewer-handoff-39-and-by-the-user) (with D107). Private script `h39_ab.py`. Numbers only.
Recorded 2026-12-31 in daytime, room lights off, a window on the user's left (the user); the control was recorded on
2026-12-17 in the evening with the room lights on. All four clips 640 by 480, 30 fps, 451 frames (15.03 s). E60a: room W,
chair centred, glasses, lit evenly with daylight from the left; Set A the black T-shirt with its print, no cardigan; Set B
the navy T-shirt with light blue horizontal stripes and a collar; both agree with the user's words. `small_then_full` face
in every frame of all four; `small` alone 87.8 to 100 %.

**Set A** (largest face of 85 px or more, every frame; validity: centre y within 10 px of the target, width 178.2 to
217.8 px):

| clip | target y | whole clip: centre x, y; width | valid | from 3.0 s: centre y; width | valid | read | V1SE live % | V2 live % | combined live % | login % (report) |
|---|---|---|---|---|---|---|---|---|---|---|
| `control_y188_P0` | 188 | 345, 188; 195 | yes | 188; 195 | yes | whole clip | 100.0 | 99.1 | 100.0 | 100.0 |
| `control_y232_P0` | 232 | 356, 230; 182 | yes | 230; 182 | yes | whole clip | 100.0 | 98.2 | 100.0 | 100.0 |
| `control_y188_b_P0` | 188 | 350, 195; 198 | yes | 194; 197 | yes | whole clip | 100.0 | 99.3 | 100.0 | 100.0 |
| control `lens_black_centred_P0` (2026-12-17) | | 340, 188; 198 | | | | | 0.0 | 60.5 | 2.4 | 0.0 |

From 3.0 s on (report only): V1SE 100.0 % in all three, V2 100.0, 99.4 and 99.2 %. First 5 s against the last 10 s: V1SE
100.0 against 100.0 % in all three (the first 5 s include the settling seconds; `control_y188_b_P0` is 216 px wide in
its first 5 s). **Rule: "not reproduced".**

Light, per clip (E60 definitions, median over every 3rd row; the beside-head bands also given apart, image left and
image right):

| clip | face luma | beside-head luma | image left | image right |
|---|---|---|---|---|
| `control_y188_P0` | 78.7 | 213.2 | 196.5 | 243.5 |
| `control_y232_P0` | 78.4 | 212.6 | 197.6 | 243.8 |
| `control_y188_b_P0` | 78.7 | 209.4 | 194.3 | 244.4 |
| `top_striped_navy_P0` | 66.6 | 193.9 | 177.9 | 233.6 |
| control `lens_black_centred_P0` (stored E60) | 77.8 | 218.9 | not stored | not stored |
| `top_dark_textured_P0` (D106) | 61.7 | 204.8 | not stored | not stored |

**Set B.** `top_striped_navy_P0`: centre 358, 218, width 194, against `top_dark_textured_P0` 352, 240, width 198; tolerance
19.8 px; the height differs by 22 px. **Rule: "not comparable"**, not read. Report only: V1SE 90.9 %, V2 11.8 % (first 5 s
6.0 %, last 10 s 14.6 %), combined 57.4 %, login share 90.5 % (`top_dark_textured_P0`: V2 2.2 %, combined 37.9 %, login
0.5 %). `top_plain_dark_P0`: no clip. `top_striped_navy_rollback_P0`: not recorded.

CPU (i5-4570, CPU only): `eval_clip` for the four clips with `small` and `full`, one after another under nice, 13:02:34
to 13:34:28 by the runner's clock; the reading 62 s wall time on two CPUs.

## 7zzzp. The evening control, offline: E67 and E68 (2026-12-31)

Method and rules: [D109](../decisions.md#d109-the-evening-control-e67-e68-offline-the-post-hoc-stripe-contrast-the-frozen-readings-of-sets-d1-and-d2-method-fixed-2026-12-31-before-any-run-or-new-clip-is-looked-at-rules-by-the-reviewer-handoff-40). Private scripts `h40_run.sh`, `h40_e67.py` (the loop of
`h39_ab.py`, run unchanged), `h40_e68.py`. Numbers only.

**E67** (fresh `eval_clip` with `small` and `full` today; largest face of 85 px or more on the `small_then_full` boxes,
every frame; `small_then_full` face in every frame of all three; score check failures 0):

| clip | session | centre x, y; width | V1SE live % | V2 live % | combined live % | login % (report) | face luma | stored E60 V1SE, V2 % | rule |
|---|---|---|---|---|---|---|---|---|---|
| `lens_black_centred_P0` (control) | 2026-12-17 | 340, 188; 198 | 0.0 | 60.5 | 2.4 | 0.0 | 77.8 | 0.0, 58.3 | stored value confirmed |
| `lens_black_weak_P0` | 2026-12-17 | 424, 188; 205 | 1.1 | 25.9 | 2.7 | 0.0 | 68.6 | 0.7, 23.8 | stored value confirmed |
| `real_nocardigan_P0` | 2026-12-15 | 430, 222; 192 | 0.0 | 10.9 | 0.4 | 0.0 | 67.2 | 0.0, 9.3 | stored value confirmed |

First 5 s against the last 10 s, V1SE: 0.0 against 0.0, 2.0 against 0.7, 0.0 against 0.0 %. The stored E60 values are over
every 3rd row, these over every frame. Control beside-head luma 218.9 (image left 214.3, image right 226.2); for the two
other clips the image-right band lies outside the frame. **Rule (control): "stored value confirmed".**

**E68** (report only, no reading; median over every 3rd row of the largest face of 85 px or more):

| clip | face B, G, R | face R/B | torso B, G, R | torso R/B | frame grey | frame above 230 % |
|---|---|---|---|---|---|---|
| `lens_black_centred_P0` (2026-12-17, evening, room lights) | 76.0, 76.2, 81.8 | 1.08 | 52.3, 60.9, 77.7 | 1.48 | 129.2 | 11.04 |
| `control_y188_P0` (2026-12-31, daylight) | 67.4, 73.4, 93.6 | 1.39 | 61.6, 75.4, 105.8 | 1.71 | 127.5 | 10.42 |
| `control_y232_P0` (same sitting) | 68.9, 72.6, 93.6 | 1.36 | 64.1, 75.5, 103.9 | 1.62 | 133.3 | 9.39 |
| `control_y188_b_P0` (same sitting) | 69.7, 73.3, 92.8 | 1.32 | 65.0, 76.3, 106.6 | 1.62 | 128.4 | 10.03 |
| `top_striped_navy_P0` (same sitting) | 58.9, 61.5, 79.6 | 1.35 | 44.5, 49.0, 65.4 | 1.47 | 120.5 | 6.45 |
| `top_dark_textured_P0` (2026-12-30) | 52.4, 57.6, 73.5 | 1.40 | 37.3, 43.8, 58.4 | 1.56 | 129.7 | 4.59 |

CPU (i5-4570, CPU only): `eval_clip` for the three clips with `small` and `full`, one after another under nice, 15:30:25
to 15:42:27 by the host's clock, two CPUs; E67 reading 63 s and E68 33 s wall time on two CPUs.

## 7zzzq. A colour cast alone: E69 (2026-12-31)

Method and rules: [D110](../decisions.md#d110-a-colour-cast-alone-and-the-stripes-beside-a-black-clip-in-one-daylight-sitting-e69-offline-the-frozen-reading-of-set-d2-day-method-fixed-2026-12-31-before-any-run-or-new-clip-is-looked-at-rules-by-the-reviewer-handoff-40a). Private script `h40a_e69.py`. **Synthetic:** a
channel gain on the full frame before the model inputs are built, the boxes of the unedited frame. Numbers only.
Largest face of 85 px or more, every frame; 450 rows per arm; face red over blue and face grey change are medians over
every 3rd row.

| clip | arm | channel, g, k | face R/B | face grey change | V1SE live % | V2 live % | combined live % |
|---|---|---|---|---|---|---|---|
| `lens_black_centred_P0` (17 Dec), 0 to 15 s | I | none, 1.000, 1.000 | 1.08 | +0.00 | 0.0 | 60.7 | 2.4 |
| | R+ | red, 1.254, 0.926 | 1.35 | -0.02 | 22.0 | 95.3 | 73.3 |
| | G | green, 1.254, 0.873 | 1.08 | +0.04 | 3.8 | 87.6 | 38.7 |
| `control_y188_P0` (31 Dec), 0 to 15 s | I | none, 1.000, 1.000 | 1.39 | +0.00 | 100.0 | 99.1 | 100.0 |
| | R- | red, 0.778, 1.085 | 1.08 | +0.01 | 92.2 | 100.0 | 100.0 |
| | G | green, 0.778, 1.140 | 1.38 | +0.00 | 79.1 | 100.0 | 100.0 |
| `spoof_screen_close_P0` (replay), 8 to 23 s | I | none, 1.000, 1.000 | 1.33 | +0.00 | 0.7 | 4.2 | 0.7 |
| | R+ | red, 1.254, 0.918 | 1.67 | +0.08 | 0.7 | 0.0 | 0.0 |

Controls I give the clips' own V1SE (0.0 and 100.0 %). V1SE change against Control I: R+ +22.0, R- -7.8; Control G
+3.8 and -20.9 points. Replay R+: V1SE +0.0, combined -0.7 points. **Rule: "no".**

CPU (i5-4570, CPU only): 16:28:30 to 16:31:10 by the host's clock, two CPUs.
