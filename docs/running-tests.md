# Running tests on the live and replay setup

Step-by-step procedures for the setup in the README ("Live test with a webcam on another machine"):
a Windows laptop streams its webcam to a Linux host, which runs the pipeline in the `fa-dev` container.

Most failed runs so far came from stray processes, not from the code: an old replay still writing to
`/dev/video10`, a second launch running next to the first (anti-spoofing fell from about 3.5 to 0.6 FPS and
two image streams got mixed), or a launch started before any video was on the device. Hence the clean slate
before every run.

Where each command runs:

| Label | Where |
|---|---|
| WIN | Windows PowerShell on the camera laptop |
| HOST | normal terminal on the Linux host |
| BOX | inside the container: `docker exec -it fa bash`, then `source /ws/install/setup.bash` |

Placeholders: `<linux-ip>` is the host's address (`hostname -I`; Wi-Fi addresses can change),
`<camera-name>` the webcam name on Windows (`ffmpeg -list_devices true -f dshow -i dummy`).

## 1. Container and terminals

1. HOST: `ls -l /dev/video10`. If missing: `sudo modprobe v4l2loopback video_nr=10 card_label=WinCam exclusive_caps=1`
   (needed after every reboot; `scripts/stream_receive.sh` and `scripts/play_clip.sh` do it too).
2. HOST: `docker ps`. If `fa` is not listed: `xhost +local:` (once per login, for rqt windows), then
   `scripts/dev_container.sh`. This terminal is now inside the container (terminal B). If Docker says the name
   `fa` is in use, `docker rm -f fa` first.
3. BOX (terminal B), once per session or after changes that are not symlinked:
   `cd /ws && colcon build --symlink-install && source install/setup.bash`
4. Every further BOX terminal: `docker exec -it fa bash`, then `source /ws/install/setup.bash`.

Terminal B is the container's main shell: `exit` there stops and deletes the container (`--rm`). Files are
safe on the host (repo, `~/clips`, `~/bags`); only the build in `/ws` is lost.

| Terminal | Where | Runs |
|---|---|---|
| WIN | Windows | webcam sender |
| A | HOST | receiver, or clip replay into `/dev/video10` |
| B | BOX | `ros2 launch ...` |
| C | BOX | parameter checks, topic echo, service calls |

## 2. Clean slate (before every run)

1. WIN: `Get-Process ffmpeg -ErrorAction SilentlyContinue`. If anything is listed: `Stop-Process -Name ffmpeg -Force`
   (an old sender also blocks the webcam).
2. HOST: `scripts/check_clean.sh`. It lists leftover `ffmpeg`, camera, replay and pipeline processes, including
   those inside the container, and whoever holds `/dev/video10`. Good result: `Clean: ...`, exit code 0.
3. If it lists anything: Ctrl+C the launch in terminal B, then on HOST `pkill -f "ffmpeg.*video10"`, and in BOX
   `pkill -f face_attendance; pkill -f image_publisher; pkill -f v4l2_camera; pkill -f rqt_image_view`.
   Run `scripts/check_clean.sh` again until it is clean.

Rule: never start a second launch while another one runs.

## 3. Live video (start order matters)

`v4l2_camera` reads the video format once at start-up. If the launch starts before video is on
`/dev/video10`, it fails with `Failed stream start` or pixel format `@ 0x0` and does not recover.

1. HOST, terminal A: `scripts/stream_receive.sh` (waits quietly for the sender).
2. WIN: `.\scripts\stream_windows.ps1 -ReceiverIp <linux-ip> -Camera "<camera-name>"`. Its window shows
   `frame=... fps=30` counting up.
3. Check video arrives: terminal A prints `frame=` lines at about 30 fps. If not: check `<linux-ip>`,
   `ping <linux-ip>` from WIN, and the firewall (`sudo ufw allow 5000/udp`).

For a recorded clip instead, skip 1 and 2: HOST, terminal A: `scripts/play_clip.sh ~/clips/<clip>.mkv`.

## 4. Pipeline

BOX, terminal B:

```bash
ros2 launch face_attendance attendance.launch.py video_device:=/dev/video10 view:=true
```

Good signs: `Requesting format: 640x480 YUYV` without `ERROR`, the expected number of enrolled faces, and no
`No images received` warning. Bad sign: `Failed stream start`: Ctrl+C, check section 3, relaunch.

BOX, terminal C:

```bash
ros2 param get /face_attendance/attendance_manager cooldown_s       # 300.0 for real tests
ros2 topic hz /camera/image_raw
ros2 topic echo /face_attendance/faces_verified --field faces --once
ros2 topic echo /face_attendance/attendance_events
```

Write down any parameter you change for a test (e.g. `cooldown_s 0.0`) and set it back afterwards.

### Throwaway data for tests and demos

Every launch writes enrollments and attendance records to `~/.ros/face_attendance/` by default (in the dev
container that is `~/fa_data` on the host, so your real enrollment is kept there). Add
`data_dir:=/tmp/fa_test` (both launch files) to use `/tmp/fa_test/faces` and `/tmp/fa_test/attendance.db`
instead. `rm -rf /tmp/fa_test` in BOX undoes every enrollment and record of the test. Use it for replays:
a replayed bag logs "present" records with the time of the recorded frames.

## 5. After every run

1. Ctrl+C the launch (B), then the receiver or clip replay (A), then the Windows sender (`q`). `exit` in C.
2. HOST: `scripts/check_clean.sh` must report clean.
3. Note the commit with the results: `git rev-parse --short HEAD`.

## 6. Test procedures

### Image test (deterministic, no camera)

Sections 2 and 4 only; nothing in section 3 is needed.

1. BOX, terminal B:
   ```bash
   ros2 launch face_attendance replay.launch.py \
       file:=/ws/src/repo/face_attendance/test/data/image_T1.jpg data_dir:=/tmp/fa_test
   ```
2. BOX, terminal C: `ros2 topic echo /face_attendance/attendance_events`
3. BOX, terminal D: `ros2 service call /face_attendance/enroll_face face_attendance_interfaces/srv/EnrollFace "{name: 't1_test'}"`

Expected: the service answers `success=True, message='Enrolled "t1_test".'`, and terminal C prints one event
with `identity: t1_test` and `liveness_score` about 0.995 a few seconds later. Repeat step 1 with
`image_F1.jpg` and `image_F2.jpg` and the same `data_dir`: `faces_verified` shows `is_live: false`, identity
`t1_test` or `unknown`, and no event. Afterwards: `rm -rf /tmp/fa_test`.

### Cooldown (`cooldown_s` 300)

With the live setup, terminal C echoing `attendance_events`. Write down the clock time of each step.

| Step | Action | Expected |
|---|---|---|
| 1 | Sit in front of the camera, face the lens, 10 s (T0) | 1 event |
| 2 to 5 | Leave 20 s, return 10 s, three times, all within 5 min of T0 | no new event |
| 6 | At T0 + 5 min 30 s, sit for 10 s | a 2nd event |

### Record and replay a bag

Record (BOX, pipeline running): `scripts/record_bag.sh <name> 60`. It records `/camera/image_raw`, `faces`,
`faces_verified` and `attendance_events` into `/bags/<name>` (about 27 MB per second, uncompressed).

Replay (camera off, throwaway data, then in another BOX terminal play only the images):

```bash
ros2 launch face_attendance attendance.launch.py camera:=false data_dir:=/tmp/fa_bag
ros2 bag play /bags/<name> --topics /camera/image_raw
```

The pipeline then processes the recorded frames as if they were live. Expect the first seconds to be slow
(model warm-up) and events stamped with the recorded frame time, not the wall clock. Frame selection differs
between replays because the pipeline is slower than 30 fps and drops frames.

Smaller bags for sharing: `scripts/shrink_bag.sh <in> <out> [start-s] [duration-s]` (mcap `zstd_small`).

### Offline evaluation (every frame, repeatable)

The live pipeline only processes about 2 to 3 of 30 frames per second, and different ones on every run.
`eval_clip` runs the same detector, recognition and liveness code on every frame of a recording instead,
with no ROS nodes running. Stop any running launch first (section 2) so the timing is not disturbed.

```bash
ros2 run face_attendance eval_clip run /clips/sweep_lossless.mkv /clips/eval/lossless
ros2 run face_attendance eval_clip run /bags/m0_live_60s /clips/eval/bag          # bag: /camera/image_raw
ros2 run face_attendance eval_clip summarize /clips/eval/lossless --liveness-threshold 0.4
ros2 run face_attendance eval_clip summarize /clips/eval/lossless --by-time 5     # table per 5 s of clip time
ros2 run face_attendance eval_clip summarize /clips/eval/spoof --from-s 10 --to-s 50 --cooldown 0 \
    --voter-fps 3,6,10,15,0                                                          # one voter line per rate
```

Input: a video, an image, a folder of images or a rosbag2 folder. Output: `<prefix>.csv` (one row per face,
one row per frame without a face; byte-identical for identical input), `<prefix>_timing.csv`, and a
summary by face width with a voter simulation. The detector runs at confidence 0.3 and every score is kept,
so `summarize` can apply any `--detector-confidence`, `--match-tolerance` or `--liveness-threshold` in
seconds. The width table ends with an `all` row; detections between the evaluation confidence and
`--detector-confidence` are reported as "not counted" (the node drops them). `--by-time S` adds a table per
S seconds (frames, empty frames, faces, judged live, liveness median, median face width, unknown faces,
match max). Faces narrower than `--min-liveness-face-px` (default 85, 0 = off) are counted in the `too far`
column and do not vote ([decisions D7](decisions.md#d7-no-liveness-verdict-below-85-px-face-width-b5)); "judged
live" stays the raw score at every width, so old and new tables compare. `--from-s` and `--to-s` judge only that part of the clip (for example only
while the spoof is held up); every table, the voter and the timing then use only those frames. The voter uses
the node's rule (`--min-consecutive`, `--min-streak`, `--min-mean-liveness`, see
[decisions D1](decisions.md#d1-time-based-vote-b8)) and is fed 3 frames per second by default, about what
the live pipeline processes with a face in view (`--voter-fps 0` for every frame, or a list such as
`3,6,10,15,0`). `--cooldown 0` lets every live streak fire, so a spoof clip shows each
event the voter would have logged. Recognition uses the faces enrolled in `~/.ros/face_attendance/faces` (`--face-db-dir` to change).
About 0.35 s per frame with a face on an i5-4570, so roughly 10 minutes for a 60 s clip.

**Another detector confidence.** The CSV keeps every detection down to 0.3, so 0.4 needs no new run:

```bash
ros2 run face_attendance eval_clip summarize /clips/eval/CLIP --detector-confidence 0.4 --by-time 5
ros2 run face_attendance eval_clip summarize /clips/eval/SPOOF --detector-confidence 0.4 --from-s 8 \
    --cooldown 0 --voter-fps 3,6,10,15,0                                             # attack part: 0 events wanted
```

**Reused names.** `--identity-reuse 0.75` simulates `identity_reuse_s` of the recognition node
([decisions D13](decisions.md#d13-re-identification-with-a-cached-name-a3-built-off-by-default)) and prints how many
embeddings it saves, how long a wrong name was shown, and the events with and without it:

```bash
ros2 run face_attendance eval_clip summarize /clips/eval/CLIP --identity-reuse 0.75 --voter-fps 3,6,10,15,0
```

**Other people enrolled.** `eval_clip run` also saves the face embeddings (`<prefix>_embeddings.npz`), so one
run can be scored with a person enrolled and again with the same person as a stranger. `enroll` builds a
throwaway face set from a still image: a new set starts with copies of the real enrolled faces, and the real
folder is only read (the command refuses to write to it, or to any folder that it did not create).

```bash
ros2 run face_attendance eval_clip enroll /clips/enroll_P1.png P1 /clips/faces_P0_P1
ros2 run face_attendance eval_clip run /clips/two_faces_P0_P1.mkv /clips/eval/two_faces_P0_P1
ros2 run face_attendance eval_clip summarize /clips/eval/two_faces_P0_P1                  # P1 is a stranger
ros2 run face_attendance eval_clip summarize /clips/eval/two_faces_P0_P1 --face-db-dir /clips/faces_P0_P1
```

A second picture of somebody who is already in the set (for example in other light) needs `--add-sample`; a face is
then compared with the closest picture of each person:

```bash
ros2 run face_attendance eval_clip enroll /clips/still_backlight.png P0 /clips/faces_two_pictures --add-sample
```

Check the `enrolled:` line of every summary. Runs made before this option have no embeddings file and must be run
again. Embeddings are biometric data like the clips: to delete a person, remove their clips, their
`/clips/eval/<clip>*` files and the face set.

**What each liveness model sees.** The liveness score is the mean of two models with different crops (2.7 and 4
times the face box). This mode runs only detection and liveness, about 50 s for a 60 s clip:

```bash
ros2 run face_attendance eval_clip liveness /clips/sweep_tilt.mkv /clips/eval/tilt
```

It writes `<prefix>_models.csv` (per model: the probability of print, real and replay, and the crop scale really
used), prints a table per face width, and draws `<prefix>_models_crops.png`: 20 faces in time order, half judged
live and half spoof where there are enough, each with the exact input of both models. The picture shows faces: keep
it out of git. A crop that does not fit in the image is shrunk, so from about 180 px face width both models get
the same crop.

**Compare liveness settings over all clips.** `docs/benchmarks/liveness_labels.csv` says which part of which clip is real
or fake. The sweep reads the saved results (no models, a few seconds per setting), prints every clip for every setting
and ends each block with PASS or FAIL against the rule of
[decisions D14](decisions.md#d14-no-change-against-the-full-frame-screen-attack-yet-b14). The first setting is the
reference:

```bash
cd /ws/src/repo
ros2 run face_attendance eval_clip sweep docs/benchmarks/liveness_labels.csv /clips/eval \
    --liveness-threshold 0.5,0.7 --min-mean-liveness 0.6,0.85 --fusion mean,min,w4=0.75
```

`--fusion` other than `mean` needs the `liveness` results of every clip. `--verdict-only` hides the tables. A new clip
needs a line in the labels file; for a fake, start after the device has covered the real face.

**Image conditions.** To see why one clip scores worse than another, a second pass measures the picture inside
the boxes that are already in the CSV (no models, about 8 s per 60 s clip):

```bash
ros2 run face_attendance eval_clip image-stats /clips/eval/lossless /clips/eval/dim     # writes <prefix>_image.csv
ros2 run face_attendance eval_clip image-stats /clips/eval/old --input /clips/renamed.mkv
ros2 run face_attendance eval_clip conditions /clips/eval/lossless /clips/eval/dim /clips/eval/spoof:22-50
```

`conditions` prints the medians per clip and, over all given clips together, live share, liveness and missing
faces per bin of: `luma` (mean grey level of the face, 0 to 255), `luma/frame` (against the whole frame),
`contrast` (standard deviation), `saturated %` (pixels at 250 or more), `red/blue` (higher is warmer light) and
`motion` (face widths per second, over 0.2 s). A frame without a detection uses the last box for up to 1 s; older
ones are left out. Compare clips at similar width (`--min-width`, `--max-width`), and give one clip alone to see
whether a pattern also holds inside it: a pooled table can just show the difference between two clips.

### Latency benchmark (bag replay, p50 and p95)

Measures how long each frame takes from the camera topic to `faces` (recognition) and to `faces_verified`
(anti-spoofing), with queues and dropped frames included, on the `m0_live_60s` bag. How and why:
[decisions D6](decisions.md#d6-how-latency-is-measured-a6-baseline-script).

1. Close the browser and anything else heavy. HOST: `scripts/check_clean.sh` (must be clean).
2. HOST: `scripts/bench_latency.sh <commit> <name> 3`, e.g. `scripts/bench_latency.sh 07232f2 base 3`.
   About 8 minutes for 3 runs. It builds that commit in a throwaway container and prints the key lines of
   each run; full summaries are in `~/clips/latency/<name>_<commit>_<i>_summary.txt`.
3. Check each summary: `publishers` must be 1 for every topic (no `WARNING` line), and the `machine` lines
   show free memory, swap and load at start and end. Note them with the result. The `offered` line must say
   10.0 Hz; it also shows how many images the nodes processed.

The bag is fed at 10 images per second (`RATE=10`, `scripts/paced_play.py`), so every run gets the same images at
the same times. `RATE=bag` gives the recorded speed, used by all runs before 2026-12-14. Never compare runs with a
different `RATE` or from different desktop sessions.

The enrolled faces in `~/fa_data/faces` (`FACES_DIR`) are mounted read-only and copied into the throwaway data
folder, so the pipeline recognises people as it does live. Runs before this option had nobody enrolled. To measure name
reuse ([D13](decisions.md#d13-re-identification-with-a-cached-name-a3-built-off-by-default)), run the same commit
twice in the same session, adjacent: `scripts/bench_latency.sh d02af08 a3_on 3 0.75` and
`scripts/bench_latency.sh d02af08 a3_off 3 0`. Give the value as the 4th argument: an environment variable set on
another line or for another command of a chain does not reach the script. A name with `_on` needs a value above 0 and a
name with `_off` must not have one. Every run checks the value the running node reports (`node reports:` line) and stops
if it differs. The `reuse:` line gives the faces embedded per second and the share of faces with a reused name.
`BENCH_HZ=3` in front of the command feeds 3 images per second, below what the pipeline handles, so the latency is
the work per frame and not mostly queue wait (at 10 Hz the processed rate is the number to compare).
`DETECTOR_INPUT=full` (or `small_then_full`) in front of the command sets the detector input size of a commit that
has the `detector_input` parameter; the `node reports:` line shows it, and the run stops if the node reports another
value.

Compare commits with the "with a face" rows (p50 and p95): frames without a face take a few ms and hide the
real cost. Run-to-run spread on the same commit is the noise; a change has to beat it.

### Demo GIF

Display-free: the frames come straight from the `debug_image` topic, so this works under Wayland, in the
container and over SSH. The container has no ffmpeg, so the GIF is built on the host.

1. HOST: `scripts/check_clean.sh` (must be clean).
2. BOX (B): T1 replay with throwaway data:
   `ros2 launch face_attendance replay.launch.py file:=/ws/src/repo/face_attendance/test/data/image_T1.jpg data_dir:=/tmp/fa_gif`
3. BOX (C): `ros2 service call /face_attendance/enroll_face face_attendance_interfaces/srv/EnrollFace "{name: 'sample_T1'}"`,
   wait for the "Marked present" line in B, then
   `python3 /ws/src/repo/scripts/capture_topic.py /clips/gif_frames --max-frames 3 --seconds 20`
4. BOX (B): Ctrl+C, then the same launch with `image_F1.jpg` (same `data_dir`). After the first `anti-spoofing:`
   line, BOX (C): the same `capture_topic.py` command again (same folder; files sort by time).
5. Repeat step 4 with `image_F2.jpg`.
6. HOST: `FPS=2 WIDTH=360 scripts/make_gif.sh ~/clips/gif_frames docs/media/demo_t1_f1_f2.gif`
   (3 frames each at 2 fps = 1.5 s per image; warns above 5 MB). Then `rm -rf /tmp/fa_gif` in BOX.

The same capture works for a bag replay (`ros2 bag play ...`) with a longer `--seconds` and no `--max-frames`.

`scripts/capture_window.sh` (screen recording of a window) only works in an X11 session: under Wayland,
x11grab records black frames.

## Symptoms

| Symptom | Likely cause | Fix |
|---|---|---|
| Old video appears | an old replay still writes to `/dev/video10` | section 2 |
| `Failed stream start`, pixel format `@ 0x0` | launch started before video was on the device | section 3, then relaunch |
| `Failed opening device /dev/video10` | container started without the device | restart the container after loading v4l2loopback |
| Receiver idle, no `frame=` lines | nothing arrives from Windows | IP, sender running, ping, firewall |
| Pipeline about 3 times slower than usual | two pipelines running | section 2 |
| Odd, mixed results in a replay | two image publishers on `/camera/image_raw` | section 2 |
| Windows sender cannot open the camera | an old Windows ffmpeg still holds it | section 2, step 1 |
| `No images received ...` in the log | no frames on `image_topic` | sections 3 and 4 |
