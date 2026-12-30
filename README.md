# Face Recognition Attendance with Anti-Spoofing (ROS2)

![build-and-test](https://github.com/sc239/realtime-face-attendance-ros2/actions/workflows/ci.yml/badge.svg)

ROS2 rebuild of my [original standalone app (v1.0)](https://github.com/sc239/realtime-face-attendance-ros2/tree/v1.0).
A camera stream is processed continuously: faces are detected and identified, every face is checked for
liveness (real person vs. printed photo or phone screen), and a person is marked present only after being
recognized **and** judged live over an unbroken streak of at least 1.5 s.

## Project history

**v1.0** (2024, [code](https://github.com/sc239/realtime-face-attendance-ros2/tree/v1.0)): a Tkinter desktop
app. Clicking "login" ran anti-spoofing and recognition on a single frame.

**v2.0** (2026): rebuilt as a ROS2 system after working on robotics perception research. What changed and why:

| v1 problem | v2 fix |
|---|---|
| Decision from one frame on a button click | Continuous stream; a person is logged only after a 1.5 s streak of recognized and live frames |
| Anti-spoofing reloaded model weights from disk on every check | Models loaded once: 76.5 ms -> 17.3 ms per frame (detection + liveness, 2-core CPU) |
| Only the most confident face was checked | Every detected face is scored, in batches |
| Recognition took the first match under the threshold, so file order mattered | Nearest enrolled face |
| Hard-coded Windows paths, no tests, no packaging | ROS2 packages, parameters, launch file, 30 tests, CI on Humble and Jazzy, Docker |

**v2.1** (M1, 2026): offline evaluation of recorded clips (`eval_clip`), a scripted latency benchmark, a time-based vote, no
liveness verdict for faces under 85 px, an optional detector input and name reuse, and a record of what was tried and
rejected (below, and [docs/decisions.md](docs/decisions.md)).

**Results on one page:** [docs/RESULTS_AT_A_GLANCE.md](docs/RESULTS_AT_A_GLANCE.md): what works, what does not, and what is
not claimed, each with its conditions.

**Next** ([roadmap](docs/roadmap.md), [issues](https://github.com/sc239/realtime-face-attendance-ros2/issues?q=label%3Amilestone)):
camera calibration, replay regression tests in CI, a C++17 multi-face tracker with a Kalman filter, a C++ hot path,
6-DoF head pose, and a head-turn challenge against screen replays.

<p align="center"><img src="docs/media/demo_t1_f1_f2.gif" width="270"
alt="Debug image: green box on an enrolled real face, then red SPOOF boxes on a printed photo and a phone screen"></p>

`/face_attendance/debug_image` from an image replay: an enrolled real face (green, liveness 0.99), then
a printed photo (red, SPOOF, 0.07) and a face on a phone screen (red, SPOOF, 0.19). Images: Minivision's
sample images (see Credits), captured with `scripts/capture_topic.py`, steps in [docs/running-tests.md](docs/running-tests.md).

Developed and tested with ROS2 **Jazzy** in Docker. CI builds and tests on **Humble**, **Jazzy** and **Lyrical**.

**Status and limits.** Every accuracy number here comes from recordings of **one person** with one webcam in one room
(see "What was measured" below); an evaluation with other people is still to come. Known limitations: a
[screen that fills the picture](#known-limitation-a-screen-that-fills-the-picture) can pass the liveness check,
results [depend on the scene](#known-limitation-scene-dependence), [recognition margins](#known-limitation-recognition-margins)
are measured on still photos only, and the [detector input](#detector-input-optional) trades missed faces against
faster logging of screen replays.

A one-page [evaluation summary](docs/evaluation_summary.md) explains how this was evaluated, what was found and what
was rejected.

## Architecture

```mermaid
flowchart LR
    cam["v4l2_camera<br/>/camera/image_raw"] --> rec["face_recognition<br/>RetinaFace + dlib embeddings"]
    cam --> spoof["anti_spoofing<br/>MiniFASNet ensemble"]
    rec -- "faces<br/>(FaceResultArray)" --> spoof
    spoof -- "faces_verified" --> mgr["attendance_manager<br/>temporal voting + SQLite"]
    spoof -- "debug_image" --> view["rqt_image_view"]
    mgr -- "attendance_events" --> out(("subscribers"))
```

| Node | Subscribes | Publishes | Services |
|---|---|---|---|
| `face_recognition` | `/camera/image_raw` (`sensor_msgs/Image`) | `faces` (`FaceResultArray`) | `enroll_face` (`EnrollFace`) |
| `anti_spoofing` | `/camera/image_raw` + `faces`, time-synchronized with `message_filters` | `faces_verified`, `debug_image` | |
| `attendance_manager` | `faces_verified` | `attendance_events` (`AttendanceEvent`) | `get_attendance` (`GetAttendance`) |

All nodes run in the `/face_attendance` namespace. Custom interfaces live in `face_attendance_interfaces`;
face boxes use the standard `vision_msgs/BoundingBox2D`.

## Install

```bash
mkdir -p ~/ros2_ws/src && cd ~/ros2_ws/src
git clone https://github.com/sc239/realtime-face-attendance-ros2.git
cd ~/ros2_ws
rosdep install --from-paths src -y --ignore-src
pip install --break-system-packages torch --index-url https://download.pytorch.org/whl/cpu
pip install --break-system-packages face_recognition      # builds dlib, needs cmake
colcon build --symlink-install
source install/setup.bash
```

**Known issue (fixed in `v2.1.0-rc.2`):** `v2.1.0-rc.1` and earlier fail at start-up with torch 2.16 or later, because
the bundled liveness weights were in torch's legacy format. Workaround for those versions:
`pip install --break-system-packages "torch<2.16" --index-url https://download.pytorch.org/whl/cpu`. From
`v2.1.0-rc.2` the weights are in the zip format and load with `weights_only=True` ([D33](docs/decisions.md#d33-re-save-the-liveness-weights-in-the-zip-format-and-load-them-with-weights_onlytrue), [models](docs/models.md)).

### Requirements and tested versions

CI builds and tests every push on three ROS 2 distros, each with a pinned torch and with the latest; a weekly run tries
the newest torch. Versions as printed by CI on 2026-12-16 (OpenCV and NumPy come from the distro):

| ROS 2 | Python | torch (pinned / latest) | OpenCV | NumPy |
|---|---|---|---|---|
| Humble | 3.10.12 | 2.14.1 / 2.14.1 (newest wheel for Python 3.10) | 4.5.4 | 1.21.5 |
| Jazzy | 3.12.3 | 2.15.0 / 2.16.0 | 4.6.0 | 1.26.4 |
| Lyrical | 3.14.4 | 2.15.0 / 2.16.0 | 4.10.0 | 2.3.5 |

dlib (through `face_recognition`) is not installed in CI, because the tests do not need it; the dev image (Jazzy) uses
dlib 20.0.1. OpenCV stays 4.x from the distro packages: do not `pip install opencv-python` into the ROS Python.

Or with Docker: `docker build -f docker/Dockerfile -t face_attendance .` then
`docker run --rm -it --device /dev/video0 -v ~/.ros:/root/.ros face_attendance`.

### Development container

The dev image has every dependency but not the code: the repo is mounted, so edits on the host are built inside.

```bash
docker build -f docker/Dockerfile.dev -t fa-dev docker/
scripts/dev_container.sh                    # shell in /ws, repo at /ws/src/repo, ~/clips at /clips, ~/bags at /bags
colcon build --symlink-install && source install/setup.bash
```

`dev_container.sh` passes `/dev/video10` (see below), `/dev/dri` and X11 for `rqt_image_view`. Enrolled faces and
`attendance.db` go to `~/fa_data` on the host (mounted at the default `~/.ros/face_attendance` inside), so they
survive the container. Set `FA_DATA` to use another folder.

## Run

```bash
ros2 launch face_attendance attendance.launch.py view:=true
# other camera / GPU:  video_device:=/dev/video2 device:=cuda:0
# no camera (e.g. play a rosbag on /camera/image_raw):  camera:=false
```

Enroll a person (exactly one face in view). Services and topics live in the `/face_attendance` namespace,
not under the node names (`/face_attendance/enroll_face`, not `/face_attendance/face_recognition/enroll_face`):

```bash
ros2 service call /face_attendance/enroll_face face_attendance_interfaces/srv/EnrollFace "{name: 'P0'}"
```

Watch attendance and query a day:

```bash
ros2 topic echo /face_attendance/attendance_events
ros2 service call /face_attendance/get_attendance face_attendance_interfaces/srv/GetAttendance "{date: ''}"   # '' = today
```

### Live demo

1. Start with a throwaway data folder, so the demo leaves your real enrolments alone:
   `ros2 launch face_attendance attendance.launch.py view:=true data_dir:=/tmp/fa_demo`
2. Enrol the test person, with nobody else in view. The service refuses with "Need exactly one face in view, found N."
   otherwise:
   `ros2 service call /face_attendance/enroll_face face_attendance_interfaces/srv/EnrollFace "{name: 'Alice'}"`
   If the answer ends with "Warning: also close to ..." the new face is within `match_tolerance` of somebody already
   enrolled, and the two can be logged as each other: with two real people at the shipped 0.6 this happened in both
   directions ([D58](docs/decisions.md#d58-p1-enrolment-and-evaluation-method-fixed-2026-12-17-before-any-p1-clip-is-run)).
3. **Start with a test log-in:** the person steps out of view and back in, and should be logged after about 1.5 s in
   view (the vote needs a live streak of 1.5 s, `min_streak_s`). If not, see step 5 before the audience arrives.
4. The debug window: a **green** box with the name and score is an enrolled face judged live; **orange** "unknown" is a
   live face that matches nobody; **red** "SPOOF" is a face judged not live; **grey** "too far" is narrower than 85 px
   and gets no verdict. A green box is one frame. The entry is written when the vote fires, after about 1.5 s of live
   frames, and then once per person every 300 s (`cooldown_s`).
5. If a real, enrolled person keeps getting a red box, change the position or the light and try again. Clothing and
   what is below the face can keep a real, enrolled person from ever being logged (see
   [scene dependence](#known-limitation-scene-dependence)). Enrolling again does not help: liveness does not use the
   enrolment.
6. See the log: `ros2 topic echo /face_attendance/attendance_events`, or the `get_attendance` call above.
7. Replace or remove a person. Enrolling again under the same name **replaces** the stored picture without asking. There
   is **no delete service**: stop the launch, delete `<data_dir>/faces/<name>.npy` (by default
   `~/.ros/face_attendance/faces/<name>.npy`) and start again. Entries already written stay in
   `<data_dir>/attendance.db`. With `data_dir:=/tmp/fa_demo`, deleting that folder removes everything.

Tune at runtime, for example:

```bash
ros2 param set /face_attendance/anti_spoofing liveness_threshold 0.7
ros2 param set /face_attendance/face_recognition process_every_n_frames 2
```

### Test data

Enrollments and attendance records go to `~/.ros/face_attendance/` by default. For tests, replays and demos,
add `data_dir:=/tmp/fa_test` to either launch file: faces and `attendance.db` then live in that folder, and
deleting it undoes the test.

### Replay an image or video file

No camera needed. `image_publisher` publishes the file on `/camera/image_raw`:

```bash
ros2 launch face_attendance replay.launch.py data_dir:=/tmp/fa_test \
    file:=/ws/src/repo/face_attendance/test/data/image_T1.jpg   # path in the dev container
ros2 launch face_attendance replay.launch.py file:=/clips/my_clip.mkv rate:=30.0
```

With `image_T1.jpg` (a real face) enrollment succeeds and an attendance event follows about a second later;
with `image_F1.jpg` or `image_F2.jpg` (spoofs) `faces_verified` shows `is_live: false` and no event is logged.
When testing spoofs right after a real face, set `cooldown_s` to 0 first, otherwise the cooldown would hide
a wrongly accepted spoof:

```bash
ros2 param set /face_attendance/attendance_manager cooldown_s 0.0
```

### Record and replay a bag

```bash
scripts/record_bag.sh my_run 60          # camera, faces, faces_verified, attendance_events into /bags/my_run
ros2 launch face_attendance attendance.launch.py camera:=false data_dir:=/tmp/fa_bag
ros2 bag play /bags/my_run --topics /camera/image_raw     # in a second terminal
```

The replayed images run through the whole pipeline again. Events carry the recorded frame time.
Uncompressed bags are large (about 27 MB per second); `scripts/shrink_bag.sh` cuts a window and compresses
it with the mcap preset `zstd_small` (15 s: 404 MB raw, 118 MB compressed).

### Live test with a webcam on another machine

The dev machine has no camera, so a Windows laptop streams its webcam over the network into a
[v4l2loopback](https://github.com/umlaeute/v4l2loopback) device. `v4l2_camera` reads it like a local camera.

```
Windows webcam -> ffmpeg (H.264, UDP) -> ffmpeg -> /dev/video10 -> v4l2_camera -> pipeline
```

Start in this order; `v4l2_camera` fails if nothing is writing into `/dev/video10` when it starts:

1. Windows (PowerShell, ffmpeg on PATH): `.\scripts\stream_windows.ps1 -ReceiverIp <linux-ip>`
2. Linux host (`sudo apt install ffmpeg v4l2loopback-dkms` once): `scripts/stream_receive.sh`
   (loads v4l2loopback as `/dev/video10` if needed, which is required after every reboot)
3. Linux host: `scripts/dev_container.sh`, then inside:
   `ros2 launch face_attendance attendance.launch.py video_device:=/dev/video10`

To repeat a test exactly, record a clip on Windows and loop it into the same device in place of steps 1 and 2:
`scripts/play_clip.sh ~/clips/my_clip.mkv`. The rest of the pipeline is unchanged.

Step-by-step procedures (clean-slate check, start order, image, cooldown and bag tests, demo GIF):
[docs/running-tests.md](docs/running-tests.md). Run `scripts/check_clean.sh` on the host before every run.

Over Wi-Fi the stream was usable (about 1 corrupt UDP packet in 2.5 minutes, measured in M0). If corruption
gets worse, use a LAN cable or SRT instead of plain UDP.

All parameters and their defaults are in [`config/params.yaml`](face_attendance/config/params.yaml).
Enrolled faces are stored in `~/.ros/face_attendance/faces/`; the `.pickle` files from the standalone app can be
copied there and load as-is.

### Camera placement and light

From recorded clips of one person with one webcam (640x480), so treat it as a starting point
([log 7j and 7m](docs/benchmarks/m0_baseline.md#7j-night-clips-2026-12-13-commit-bb1bed6)):

- Do not point a lamp at a face close to the camera. At about 190 px face width, 220 of 600 frames had no
  detected face with a lamp on the face, 33 of 600 without it. The other clips used the ceiling light only.
- Glasses are fine in even light. With the lamp and glasses together, 197 of 218 close faces were judged live, against
  161 of 162 with the lamp and no glasses.
- Keep the face between about 85 and 175 px wide. Narrower faces get no liveness verdict (`min_liveness_face_px`).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `v4l2_camera`: "Failed opening device /dev/video10" | The container was started without the device. Devices cannot be added to a running container: start the receiver first, then `scripts/dev_container.sh`. |
| `v4l2_camera`: "Failed mapping device memory", pixel format "@ 0x0" | Nothing is writing into `/dev/video10`. Start the sender and receiver before the launch. |
| `face_recognition`: "No images received ..." | No camera frames on `image_topic`; same causes as above, or a wrong `image_topic`. |
| `ros2 node list` or rqt_graph empty although nodes run | Stale ROS daemon cache: `ros2 daemon stop && ros2 daemon start`. |
| "permission denied" on the Docker socket in new terminals | After `sudo usermod -aG docker $USER`, log out and back in (`newgrp docker` only fixes the current terminal). |
| amdgpu / radeonsi errors from rqt in Docker | No GPU access in the container; rqt falls back to CPU rendering. Harmless. |
| Service not found | Use the namespace path, e.g. `/face_attendance/enroll_face`. |
| Pipeline suddenly much slower, or boxes that do not fit the image | A second launch is still running in another terminal: it doubles the CPU load and publishes a second image stream on `/camera/image_raw`. Check `ros2 node list` (or `ps`) and stop leftovers before each run. |

## How it works

- **Detection:** RetinaFace SSD (Caffe model, OpenCV DNN). Returns every face, not only the most confident one.
- **Recognition:** 128-d dlib embeddings via `face_recognition`, computed only for detected boxes; nearest enrolled
  face within `match_tolerance` (default 0.6).
- **Anti-spoofing:** ensemble of two MiniFASNet models from
  [Silent-Face-Anti-Spoofing](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing), on crops at two scales
  around each face. Models are loaded once at start-up.
- **Decision:** a person is logged after a streak of frames where they are both recognized and live that has at
  least `min_consecutive_frames` (default 5) frames, lasts at least `min_streak_s` (default 1.5 s) and has a mean
  liveness of at least `min_mean_liveness` (default 0.6); then not again for `cooldown_s` (default 5 min). A frame
  where they are seen but judged not live breaks the streak; a frame where they are not detected does not, unless
  nothing is seen for `max_gap_s` (1 s). Faces narrower than `min_liveness_face_px` (default 85 px in a
  640x480 image) are too small for a liveness verdict: they are marked `too_far` (grey box) and do not vote
  ([why](docs/decisions.md#d7-no-liveness-verdict-below-85-px-face-width-b5)). The time condition keeps the vote equally strict however fast the
  pipeline runs: on a recorded iPad screen attack, 5 frames in a row passed 14 times when every frame was
  processed, and the time-based vote passed 0 times at 3, 6, 10, 15 and 30 fps
  ([decisions](docs/decisions.md#d1-time-based-vote-b8)).
- **Optional name reuse (off by default):** with `identity_reuse_s` above 0, a face that stays in the same place reuses
  its last name instead of a new embedding. On a saturated 10 Hz bag with one person in view (i5-4570, CPU only, commit
  `d02af08`) the pipeline processed 6.9 to 7.4 Hz instead of 4.7 to 4.9 Hz, 70 % of faces named by reuse.
- Conditions of that number: 264 MiB of swap in use during the runs; not tested with several people in view or at 3 Hz
  ([D13](docs/decisions.md#d13-re-identification-with-a-cached-name-a3-built-off-by-default),
  [log 7z](docs/benchmarks/m0_baseline.md#7z-name-reuse-checked-benchmark-swap-clip-regression-extra-pictures-a3-a9-2026-12-15)).

### Detector input (optional)

The detector shrinks each frame to about 192x192 pixels in area before it looks for faces. The parameter
`detector_input` of `face_recognition` (settable while the node runs) chooses the input:

| Value | What it does | Detection time per frame (i5-4570, CPU only) |
|---|---|---|
| `small` (default) | the shrunk frame only | about 4 ms |
| `small_then_full` | the shrunk frame, and the whole 640x480 frame only when no face was found | about 4 ms, about 17 to 20 ms more on frames where the second pass runs |
| `full` | the whole frame every time | about 17 to 20 ms |

`small_then_full` gives the same result as `small` on every frame where `small` finds a face, and finds faces that
`small` misses: on recorded clips of one person it found 186 to 340 more real faces per clip in dim light, with
sunglasses, a cap or a scarf, and at extreme head poses, 91.6 to 100 % of them judged live, and logged the person 0.6
to 4.0 s sooner in dim light and with accessories when 3 to 10 frames per second are processed. Use it when people are missed in poor light or with accessories.

The price: it also finds more faces on screens and photos. Five recorded photo and screen attacks still logged nobody,
but the screen that fills the picture (the limitation below) was logged sooner, at 5.6 s instead of 11.6 s when 10
frames per second are processed. So the default stays `small`, and `full` was not checked on the attack clips
([D17](docs/decisions.md#d17-detector-input-an-optional-parameter-default-small-e15),
[log 7zb](docs/benchmarks/m0_baseline.md#7zb-safety-re-check-of-small_then_full-attack-clips-light-and-accessories-e15-2026-12-15)).

### What was measured, and what was not

All recordings show one person (the author), with one webcam at 640x480, in one room, evaluated on an i5-4570, CPU only.
22 recordings are labelled real or fake part by part ([liveness_labels.csv](docs/benchmarks/liveness_labels.csv)).

| | Measured | Not measured |
|---|---|---|
| Camera | one webcam at 640x480; one clip also as an H.264 stream | other cameras, lenses and resolutions |
| Light | ceiling light at night, a desk lamp on the face, a dimmed room, a window behind the person | daylight from the side, outdoors, coloured light, crops darker than grey 80 of 255 at 85 px or wider ([D21](docs/decisions.md#d21-no-brightening-of-dark-crops-e18-rejected)) |
| Distance | face widths from 40 px (the smallest box kept) to more than 200 px; liveness verdicts from 85 px | |
| Pose and look | head tilt and turn, glasses, sunglasses, cap, scarf | masks, heavy make-up |
| Attacks | photos on a phone and an iPad, iPad videos at arm's length, close, and filling the picture | printed photos (except the Minivision sample image), masks, other phones and screens, other people's faces |
| People | one enrolled person; one second real person (three clips); 5715 public still photos (LFW) as strangers | other people in front of the webcam, several people in view at once |

So the package is not shown to work in "any lighting": it worked in the conditions on the left and is untested in the
conditions on the right.

### Known limitation: a screen that fills the picture

The anti-spoofing models do **not** reliably stop a good video of an enrolled person on a screen that fills most of the
camera picture. In one recorded test with an iPad, 507 of 941 fake faces were judged live and the person was logged.
Without the 5 minute pause after a log entry there would have been 15 wrong entries at 3 frames per second and 31 at 10.
Six other recorded attack parts (photos on a phone and an iPad, iPad videos from arm's length and from close with the
edge of the device in view) gave 0 events, also when every frame was processed. In a software simulation that darkened the picture (gamma 2.2 and 3.0), the close iPad video did log the person ([E20](docs/benchmarks/m0_baseline.md#7zh-synthetic-degradation-sweep-where-detection-liveness-and-recognition-break-e20-2026-12-16)),
and a real test confirmed it: **in a dark room an iPad held close, showing a video of the enrolled person, logged the
person** after about 10 s with either detector input (3 wrong entries at 3 frames per second and 38 at every frame
without the 5 minute pause). The screen lights the fake face (grey 75 of 255, against 32 to 36 for the real face in the
same room), so a brightness threshold cannot stop it
([log 7zzg](docs/benchmarks/m0_baseline.md#7zzg-the-two-dark-clips-a-real-close-screen-replay-in-a-dark-room-2026-12-17)). All of this is one person and a few
devices, so it is not a general accuracy claim. Other thresholds, model weights and crops did not solve it
([numbers](docs/benchmarks/m0_baseline.md#7p-the-full-frame-screen-can-the-existing-models-stop-it-b14-e9-e12),
[decision](docs/decisions.md#d14-no-change-against-the-full-frame-screen-attack-yet-b14)). Do not use this package as the
only protection where somebody has a reason to cheat without being watched. A head-turn challenge is not built; an
offline test of one found that the moving face in this replay passes a single 25 degree challenge in 18.8 % of tries
([log 7zt](docs/benchmarks/m0_baseline.md#7zt-can-a-prompted-head-turn-be-verified-at-our-frame-rate-e29-design-spike-2026-12-16)).
That is a negative result for a defence that does not exist yet, not a measurement of the package.

**Optional stricter setting:** `min_mean_liveness: 0.85` instead of 0.6 (in `config/params.yaml`, or while running:
`ros2 param set /face_attendance/attendance_manager min_mean_liveness 0.85`). It gave 0 wrong entries on that recording
at every frame rate. The price: of 15 recordings of a real person, one was never logged (`far_upright_2_P0`), one in
dim light was not logged at 3 frames per second, and one was logged after 21.7 s instead of 4.7 s. It was chosen on the
same recording it is judged on and is not checked on a second device, so it is not the default. On the dark-room
replay it also gave 0 wrong entries, and the real person in the dark room was still logged (with
`detector_input: small_then_full` at every frame rate). With a second real person it cost more: of P1's three clips, one
was never logged at 3 or 10 frames per second and one only after 15.5 to 17 s instead of under 2 s; the strict profile
of D31 costs the same. `detector_input: small_then_full` with the shipped vote does not help against either replay (more
full-frame events). So 0.85 is an option for a place where a wrong entry matters more than a slow or missed one
([log 7zzi](docs/benchmarks/m0_baseline.md#7zzi-vote-profile-and-detector-input-the-price-list-e43-2026-12-18)).

### Known limitation: recognition margins

- **Strangers:** of 5715 public face photos (LFW), 36 were within the match tolerance 0.6 of my one enrolled picture
  (63 per 10,000 for one enrolled person), and on average 50 per 10,000 for 197 other people enrolled the same way.
  These are single still photos, not webcam frames, and the vote needs 5 frames over 1.5 s, so this is not the rate at
  which a stranger would be logged as somebody else; that is not measured yet. Every extra enrolled picture adds about
  as many look-alikes, so the package enrolls one picture per person. Measured on LFW photos with five diverse
  pictures per person, adding pictures alone makes strangers match more often (30 enrolled, 0.6: 32.2 % with five
  pictures against 14.0 % with one); five pictures help only together with a stricter tolerance
  ([log 7zz](docs/benchmarks/m0_baseline.md#7zz-several-enrolment-pictures-against-the-tolerance-e35-2026-12-17)).
- **Two real people at the camera:** with a second person (P1, three clips) the shipped tolerance 0.6 failed in both
  directions. With only P1 enrolled, I (P0, not enrolled) was logged as P1 in 14 of 18 recordings; with only me
  enrolled, P1 was logged as me in 2 of P1's 3 clips. At 0.55 I was still logged as P1 in 9 of 18 recordings, and P1 was
  never logged as me; at 0.5 neither happened. With both of us enrolled nobody got the wrong name. This is one pair of
  people, so it does not say how often it happens, but it is the first measurement of real people at the camera
  ([log 7zzf](docs/benchmarks/m0_baseline.md#7zzf-p1-the-second-person-enrolment-genuine-side-cross-test-and-enrolment-sources-2026-12-17)).
  The enrol service warns when a new face is within the tolerance of somebody already enrolled; take that warning
  seriously. The pair is unusual rather than typical of webcams: P1 matched 60 % of my frames, more than 99.76 % of 415
  LFW people did, while LFW strangers matched my webcam frames as rarely as they match each other's photos (0.76 %)
  ([log 7zzj](docs/benchmarks/m0_baseline.md#7zzj-look-alike-pair-or-domain-effect-e40-and-d73-2026-12-18)). No
  tolerance and enrolment combination tested kept both of us recognised and separated us
  ([log 7zzl](docs/benchmarks/m0_baseline.md#7zzl-decision-sheet-for-match_tolerance-and-enrolment-e41-2026-12-18)).
  Offline, an optional cap on the mean match distance of the whole streak (0.50) removed every wrong log of this pair
  and delayed no real one ([log 7zzk](docs/benchmarks/m0_baseline.md#7zzk-a-cap-on-the-mean-match-distance-of-a-streak-e42-2026-12-18)),
  but it did not hold up under stress: with other enrolment pictures of me, real streaks reached 0.57 and in one case
  came closer than the wrong ones, and 3 % of simulated look-alike streaks from LFW stayed under 0.50, so no single cap
  value passed. It is not shipped and not recommended as it stands
  ([log 7zzs](docs/benchmarks/m0_baseline.md#7zzs-the-streak-distance-cap-under-stress-e49-2026-12-18)).
- **Enrolment has no access control:** anyone who can reach the ROS network can call the enrol service and add a person,
  or replace a stored picture under an existing name, without any message to the operator. Run the node only on a
  network you control.
- **More people enrolled, more look-alikes:** the chance that a stranger photo is within 0.6 of at least one enrolled
  person grows with the roster: 4.9 % with 10 people and 13.7 % with 30 (9.8 to 17.5 % from one random roster to
  another), against 1.0 % and 3.2 % at tolerance 0.55. This describes the shipped default, measured on single LFW
  photos with random LFW people as the roster, frame by frame, without the vote; how often a stranger at the camera
  would be logged is not measured yet. The default stays 0.6 until that is measured
  ([log 7zs](docs/benchmarks/m0_baseline.md#7zs-should-match_tolerance-change-evidence-for-the-owner-d38-memo-2026-12-16)).
- **Slow check-in at a distance in backlight:** with a window behind the person, 89 of 414 faces at 65 to 95 px wide
  were not recognised (21 %; 4 to 16 % in two other clips). The person is still logged when they come closer.
- Numbers and method: [log 7t and 7z](docs/benchmarks/m0_baseline.md#7t-strangers-from-lfw-against-1-2-and-3-enrolled-pictures-a9-e10-offline),
  [decision D15](docs/decisions.md#d15-several-enrolled-pictures-per-person-a9-not-used-by-the-node-yet).

### Known limitation: the liveness verdict flickers

The vote uses the mean of the two liveness models' scores. On some real people the 4x model is fairly sure (mean 0.75 to 0.88)
and the 2.7 model is not (mean about 0.37), so the mean sits within 0.1 of the 0.5 line in more than half of the frames and
small changes of the 2.7 model flip the verdict: about 5 times a second on a person walking in, with frames close to
independent of each other ([D100](docs/decisions.md#d100-is-the-flicker-the-combined-score-at-the-line-and-do-large-faces-matter-e58-method-fixed-2026-12-29-before-any-run-rules-by-the-reviewer), offline, stored
clips). What moves the 2.7 model from one real frame to the next is not known; box jitter of the detector does not
explain it. On stored recordings, shifting the whole picture by 2 pixels (the detector then finds a slightly different
box) moves the 2.7 model's live share by up to 53 points ([D94](docs/decisions.md#d94-what-makes-v2-flicker-e57-method-fixed-2026-12-27-before-any-run-rules-by-the-reviewer)). The
shipped vote needs 1.5 s of unbroken live frames, so it absorbs the flicker only at low frame rates; the tolerant vote
(pull request #46, not merged) absorbs it at any rate: it accepts 1.5 s with up to 20 % not-live frames and no not-live
run over 0.5 s. A real person's not-live frames are scattered, so such windows are common; on the two stored screen
replays it did not log earlier than the shipped vote (D89). Averaging the score over several crops did not help
([D20](docs/decisions.md#d20-no-averaging-over-box-jitters-e17-rejected)). Large faces are not judged worse within a recording
(E58: 8 of 9 recordings with both sizes within 5 points). Most recordings that are never logged have only large faces,
so for them this is not tested; one of them (`sweep_tilt`) has mostly small faces, so size is not the whole story.

### Known limitation: scene dependence

In one camera set-up (face right of centre, a bag on the wall behind, black top, night light, glasses) the package
fails a real, enrolled person in two ways:

- **Detection:** the detector shrinks each frame to about 192x192 pixels before it looks for faces, and at that size it
  found no face in 451 of 451 frames in each of two 15 s clips. On the whole 640x480 frame it found the face in every
  frame. In a clip with a centred face and a plain background the shrunk input found 89 % of the frames.
- **Liveness:** measured offline with whole-frame detection, the real face was judged live in 0.4 % (T-shirt) and
  29.7 % (striped cardigan) of the frames, against 98.0 % in the centred clip, so nobody was logged.

The cause is not fully isolated, but clothing matters, and it can keep a real, enrolled person from ever being logged.
In three later clips of the same person in the same spot, a teal sweatshirt instead of a black T-shirt raised the live
share from 2.7 to 63.9 % (full-size detector), while moving the chair to the centre did not help (0.0 %). Even so, with
the shipped detector and vote the person was logged in none of the three clips, the teal one included: its frames were
judged live just often enough (70.6 %) but never with the mean liveness the vote needs. This is supported by one person
in one set-up: the three black T-shirt clips that fail are the same person, room and camera on two days, not three
independent cases. A synthetic test points to edges and texture below the face rather than its darkness, and the change
that helped the real person (a flat region below the face) also helped a screen replay, so no clothing advice follows
([log 7zzc](docs/benchmarks/m0_baseline.md#7zzc-the-lens-clips-clothing-and-chair-position-changed-one-at-a-time-2026-12-17)). With
`detector_input: small_then_full` (see "Detector input" above) the face is found in all 451 frames, but liveness stays
low, so this does not fix the set-up. Place the camera so the face is near the centre in front of a plain background,
and check that a test person is logged before relying on it
([log 7za](docs/benchmarks/m0_baseline.md#7za-one-camera-set-up-no-face-found-low-liveness-e15-e13-2026-12-15)).

Liveness also depends on what surrounds the face. In a simulation on recorded clips, replacing the surroundings with
replicated edges made the close screen replay live in 100 % of the frames (51 events at 3 frames per second instead of
0), and flat uniform surroundings rejected every real face; a real plain wall is untested. A full-frame screen replay
already passes about half of the time (507 of 941 fake faces live, see above)
([log 7zp](docs/benchmarks/m0_baseline.md#7zp-does-the-surroundings-of-the-face-alone-move-the-liveness-verdict-e26-surroundings-ablation-2026-12-16)).

## What was tried and rejected

Each of these was judged by a rule fixed before the numbers; none passed, so nothing was changed.

- **Other thresholds, vote means, crops and per-model weights against the full-frame screen**
  ([D14](docs/decisions.md#d14-no-change-against-the-full-frame-screen-attack-yet-b14),
  [log 7p](docs/benchmarks/m0_baseline.md#7p-the-full-frame-screen-can-the-existing-models-stop-it-b14-e9-e12)):
  6 crops, 6 weightings of the two models, 15 pairs of crops, 4 thresholds and 5 vote means, 1020 settings in all.
  0 pass; 454 stop every fake but break at least 3 checks on real recordings. Asking both models to agree does not help:
  both say live at the same time in 371 of 941 fake faces. The closest setting, a vote mean of 0.85, is offered as an
  optional stricter setting above.
- **Another anti-spoofing model**, MiniFAS ONNX from suriAI/face-antispoof-onnx (D14,
  [log 7u](docs/benchmarks/m0_baseline.md#7u-another-anti-spoofing-model-minifas-onnx-from-suriaiface-antispoof-onnx-b14-experiment)):
  it stops the full-frame screen (0 of 941 fake faces live) but judges 1 of 3945 real faces in backlight live and lets
  308 of 392 faces of a photo on a phone through. Of 70 settings, alone or averaged with today's score, none passes.
- **A larger or smaller face box before the liveness crop**
  ([D19](docs/decisions.md#d19-the-face-box-size-is-not-a-safe-lever-for-liveness-e16-closed),
  [log 7zc](docs/benchmarks/m0_baseline.md#7zc-liveness-and-the-size-of-the-face-box-e16-e17-2026-12-15)): growing the box
  by 1.08 or 1.15 moves the full-frame fake by +0.4 and -0.4 points. Shrinking it to 0.85 raises a weak real recording by
  30.4 points but both screen fakes by 18.3 points, so the box size moves real and fake faces the same way.
- **Averaging over three box sizes** (0.92, 1.0, 1.08;
  [D20](docs/decisions.md#d20-no-averaging-over-box-jitters-e17-rejected)): at most +4.7 points on a real recording,
  -2.0 points on the dim one, and 42.7 ms more per face (62.8 against 20.2 ms, i5-4570, CPU only).
- **Brightening dark crops** by gamma or CLAHE ([D21](docs/decisions.md#d21-no-brightening-of-dark-crops-e18-rejected),
  [log 7zd](docs/benchmarks/m0_baseline.md#7zd-brightening-dark-crops-before-the-liveness-models-e18-2026-12-15)): the weak
  recordings are not dark at the crop (3 of 1447 crops below grey 80 in the dim one), no weak recording moved by more than
  0.3 points, and CLAHE lowered real faces in backlight by up to 24.5 points.

The weak recordings are therefore not explained by the box or the brightness of the crop; a cause in the scene is
unproven. The next steps are in the [roadmap](docs/roadmap.md).

## Performance

Measure on your own machine; each node logs its FPS and processing time every 5 s. Useful commands:

```bash
ros2 topic hz /camera/image_raw
ros2 topic hz /face_attendance/faces_verified
```

| Measurement | Hardware | Result |
|---|---|---|
| Detection + liveness per frame, standalone code (weights reloaded per call) | 2-core cloud CPU | 76.5 ms |
| Detection + liveness per frame, this package | 2-core cloud CPU | 17.3 ms |
| Camera image to verified faces, bag replayed at recorded speed (`scripts/bench_latency.sh`, 3 runs, commit `4f0da11`) | i5-4570, CPU only | p50 1365 to 1629 ms, including queue wait; 60 to 69 % of the 10.8 to 12.1 images per second processed |
| End-to-end pipeline FPS | _your machine_ | _fill in_ |

**Finding: the BLAS library limits the rate (not shipped).** dlib in the development image (`fa-dev`) links the reference BLAS,
so one embedding takes about 240 ms and the pipeline processes about 4 Hz with one face and under 2 Hz with two
([D78](docs/decisions.md#d78-which-blas-dlib-uses-and-openblas-in-a-throwaway-container-s2b-method-fixed-2026-12-18-before-any-run)). With OpenBLAS swapped in
inside a throwaway container (embeddings within 1.4e-6 of the reference ones), the same pipeline processed (anti-spoofing, 30 Hz offered) 15.7 Hz with
one face and 9.5 to 10.1 Hz with two, end to end p50 46 to 87 ms (reference BLAS, 10 Hz offered: 377 ms with one face, 2624 ms with two; i5-4570, CPU only;
[log 7zzy](docs/benchmarks/m0_baseline.md#7zzy-openblas-operating-point-e52-2026-12-18)). It is not adopted: the
attendance vote was validated at about 4 to 5 Hz, and at other rates some first-log times move by more than a second,
in both directions ([D82](docs/decisions.md#d82-the-operating-point-with-openblas-e52-method-fixed-2026-12-18-before-any-run)).
Holding today's rate with `process_every_n_frames` does not work: images are lost in transport before the nodes, so the
processed rate varies from run to run (6 gave 4.0 Hz with one face and 1.7 or 3.9 Hz with two;
[D92](docs/decisions.md#d92-does-process_every_n_frames-hold-the-validated-rate-e52b-timing-method-fixed-2026-12-27-before-any-run)).
The candidate fix is OpenBLAS together with a vote that tolerates short not-live gaps, so that it does not depend on the
rate ([D89](docs/decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer),
offline only, pull request #46, off by default and not merged). Neither is shipped or tested live.
OpenBLAS itself is built in pull request #49, which is to be merged only together with #46.

What the tolerant vote fixes, and what it does not ([D89](docs/decisions.md#d89-a-continuity-rule-that-does-not-depend-on-the-sampling-rate-e55-and-q13-method-fixed-2026-12-27-before-any-run-rule-by-the-reviewer)): it removes the dependence on the
rate for people whom the liveness models judge live in most frames (70 to 85 %) but in short runs, such as a person
walking in (logged at 4.9 to 5.3 s at every tested rate instead of 6 to 16 s). It does nothing for scenes where the
liveness verdict is "not live" in nearly every frame (a black top below the face, a cardigan, a tilted head in one
set-up): those people stay unlogged with either vote. The benefit was measured on two people and is not yet tested on
new recordings.

Offline evaluation of a recording, every frame and repeatable: `ros2 run face_attendance eval_clip run <video|bag> <prefix>`
(see [docs/running-tests.md](docs/running-tests.md)).

First hand measurements on an i5-4570 (CPU only), including accuracy sweeps over distance, head pose, light and
stream compression: [docs/benchmarks/m0_baseline.md](docs/benchmarks/m0_baseline.md). Scripted latency method:
[D6](docs/decisions.md#d6-how-latency-is-measured-a6-baseline-script); numbers in
[log 7l](docs/benchmarks/m0_baseline.md#7l-latency-baseline-in-the-quiet-xfce-session-2026-12-14-pre_a3_xfce-commit-4f0da11).

## Tests

```bash
colcon test --packages-select face_attendance && colcon test-result --verbose
# or, without ROS:  cd face_attendance && python3 -m pytest test
```

Tests cover the attendance voting and cooldown logic, the face database, and the real detector and MiniFASNet models
on Minivision's sample images (one real face, two spoofs).

## Credits

- Anti-spoofing models, face detector and sample images: Minivision,
  [Silent-Face-Anti-Spoofing](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing), Apache License 2.0
  (vendored at commit b6d5f04, see `face_attendance/face_attendance/third_party/minifasnet/README.md`).
- Face embeddings: [face_recognition](https://github.com/ageitgey/face_recognition) / dlib.

This project is MIT licensed; the third-party parts keep their own licenses (see [LICENSE](LICENSE)).
