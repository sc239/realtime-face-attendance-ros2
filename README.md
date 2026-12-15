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

**Next** (tracked in [issues](https://github.com/sc239/realtime-face-attendance-ros2/issues?q=label%3Amilestone)):
offline evaluation and latency benchmarks on recorded clips, camera calibration, replay regression tests in CI,
a C++17 multi-face tracker with a Kalman filter, a C++ hot path, and 6-DoF head pose.

<p align="center"><img src="docs/media/demo_t1_f1_f2.gif" width="270"
alt="Debug image: green box on an enrolled real face, then red SPOOF boxes on a printed photo and a phone screen"></p>

`/face_attendance/debug_image` from an image replay: an enrolled real face (green, liveness 0.99), then
a printed photo (red, SPOOF, 0.07) and a face on a phone screen (red, SPOOF, 0.19). Images: Minivision's
sample images (see Credits), captured with `scripts/capture_topic.py`, steps in [docs/running-tests.md](docs/running-tests.md).

Developed and tested with ROS2 **Jazzy** in Docker. CI builds and tests on **Humble**, **Jazzy** and **Lyrical**.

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
ros2 service call /face_attendance/enroll_face face_attendance_interfaces/srv/EnrollFace "{name: 'Swarnava'}"
```

Watch attendance and query a day:

```bash
ros2 topic echo /face_attendance/attendance_events
ros2 service call /face_attendance/get_attendance face_attendance_interfaces/srv/GetAttendance "{date: ''}"   # '' = today
```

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
  pipeline runs: on a recorded phone-screen attack, 5 frames in a row passed 14 times when every frame was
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

### Known limitation: a screen that fills the picture

The anti-spoofing models do **not** reliably stop a good video of an enrolled person on a screen that fills most of the
camera picture. In one recorded test with an iPad, 507 of 941 fake faces were judged live and the person was logged.
Without the 5 minute pause after a log entry there would have been 15 wrong entries at 3 frames per second and 31 at 10.
Six other recorded attack parts (photos on a phone and an iPad, iPad videos from arm's length and from close with the
edge of the device in view) gave 0 events, also when every frame was processed. All of this is one person and a few
devices, so it is not a general accuracy claim. Other thresholds, model weights and crops did not solve it
([numbers](docs/benchmarks/m0_baseline.md#7p-the-full-frame-screen-can-the-existing-models-stop-it-b14-e9-e12),
[decision](docs/decisions.md#d14-no-change-against-the-full-frame-screen-attack-yet-b14)). Do not use this package as the
only protection where somebody has a reason to cheat without being watched.

**Optional stricter setting:** `min_mean_liveness: 0.85` instead of 0.6 (in `config/params.yaml`, or while running:
`ros2 param set /face_attendance/attendance_manager min_mean_liveness 0.85`). It gave 0 wrong entries on that recording
at every frame rate. The price: of 15 recordings of a real person, one was never logged (`far_upright_2_P0`), one in
dim light was not logged at 3 frames per second, and one was logged after 21.7 s instead of 4.7 s. It was chosen on the
same recording it is judged on and is not checked on a second device, so it is not the default.

### Known limitation: recognition margins

- **Strangers:** of 5715 public face photos (LFW), 36 were within the match tolerance 0.6 of my one enrolled picture
  (63 per 10,000), and on average 50 per 10,000 for 197 other people enrolled the same way. These are single still photos,
  not webcam frames, and the vote needs 5 frames over 1.5 s, so this is not the rate at which a stranger would be logged
  as somebody else; that is not measured yet. Every extra enrolled picture adds about as many look-alikes, so the
  package enrolls one picture per person.
- **Slow check-in at a distance in backlight:** with a window behind the person, 89 of 414 faces at 65 to 95 px wide
  were not recognised (21 %; 4 to 16 % in two other clips). The person is still logged when they come closer.
- Numbers and method: [log 7t and 7z](docs/benchmarks/m0_baseline.md#7t-strangers-from-lfw-against-1-2-and-3-enrolled-pictures-a9-e10-offline),
  [decision D15](docs/decisions.md#d15-several-enrolled-pictures-per-person-a9-not-used-by-the-node-yet).

### Known limitation: scene dependence

In one camera set-up (face right of centre, a bag on the wall behind, black top, night light, glasses) the package
fails a real, enrolled person in two ways:

- **Detection:** the detector shrinks each frame to about 192x192 pixels before it looks for faces, and at that size it
  found no face in 451 of 451 frames in each of two 15 s clips. On the whole 640x480 frame it found the face in every
  frame. In a clip with a centred face and a plain background the shrunk input found 89 % of the frames.
- **Liveness:** measured offline with whole-frame detection, the real face was judged live in 0.4 % (T-shirt) and
  29.7 % (striped cardigan) of the frames, against 98.0 % in the centred clip, so nobody was logged.

The cause is not isolated: clothing, background and pose change together between these clips. With
`detector_input: small_then_full` (see "Detector input" above) the face is found in all 451 frames, but liveness stays
low, so this does not fix the set-up. Place the camera so the face is near the centre in front of a plain background,
and check that a test person is logged before relying on it
([log 7za](docs/benchmarks/m0_baseline.md#7za-one-camera-set-up-no-face-found-low-liveness-e15-e13-2026-12-15)).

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
| End-to-end pipeline FPS | _your machine_ | _fill in_ |

Offline evaluation of a recording, every frame and repeatable: `ros2 run face_attendance eval_clip run <video|bag> <prefix>`
(see [docs/running-tests.md](docs/running-tests.md)).

First hand measurements on an i5-4570 (CPU only), including accuracy sweeps over distance, head pose, light and
stream compression: [docs/benchmarks/m0_baseline.md](docs/benchmarks/m0_baseline.md). Scripted latency numbers follow in M1.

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
