# Face Recognition Attendance with Anti-Spoofing (ROS 2)

![build-and-test](https://github.com/sc239/realtime-face-identification-ros2/actions/workflows/ci.yml/badge.svg)

ROS 2 rebuild of my [original standalone app (v1.0)](https://github.com/sc239/realtime-face-identification-ros2/tree/v1.0).
A camera stream is processed continuously: faces are detected and identified, every face is checked for
liveness (real person vs. printed photo or phone screen), and a person is marked present only after being
recognized **and** judged live over several consecutive frames.

## Project history

**v1.0** (2024, [code](https://github.com/sc239/realtime-face-identification-ros2/tree/v1.0)): a Tkinter desktop
app. Clicking "login" ran anti-spoofing and recognition on a single frame.

**v2.0** (2026): rebuilt as a ROS 2 system after working on robotics perception research. What changed and why:

| v1 problem | v2 fix |
|---|---|
| Decision from one frame on a button click | Continuous stream; a person is logged only after 5 consecutive recognized and live frames |
| Anti-spoofing reloaded model weights from disk on every check | Models loaded once: 76.5 ms -> 17.3 ms per frame (detection + liveness, 2-core CPU) |
| Only the most confident face was checked | Every detected face is scored, in batches |
| Recognition took the first match under the threshold, so file order mattered | Nearest enrolled face |
| Hard-coded Windows paths, no tests, no packaging | ROS 2 packages, parameters, launch file, 30 tests, CI on Humble and Jazzy, Docker |

**Next** (tracked in [issues](https://github.com/sc239/realtime-face-identification-ros2/issues)): C++17 multi-face
tracker with a Kalman filter, camera calibration and 6-DoF head pose, latency benchmarks on rosbag replays.

<!-- Add a demo GIF here: record /face_attendance/debug_image with rqt_image_view or a screen recorder. -->

Tested with ROS 2 **Jazzy** (Ubuntu 24.04). CI also builds on **Humble** (Ubuntu 22.04).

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
git clone https://github.com/sc239/realtime-face-identification-ros2.git
cd ~/ros2_ws
rosdep install --from-paths src -y --ignore-src
pip install --break-system-packages torch --index-url https://download.pytorch.org/whl/cpu
pip install --break-system-packages face_recognition      # builds dlib, needs cmake
colcon build --symlink-install
source install/setup.bash
```

Or with Docker: `docker build -f docker/Dockerfile -t face_attendance .` then
`docker run --rm -it --device /dev/video0 -v ~/.ros:/root/.ros face_attendance`.

## Run

```bash
ros2 launch face_attendance attendance.launch.py view:=true
# other camera / GPU:  video_device:=/dev/video2 device:=cuda:0
# no camera (e.g. play a rosbag on /camera/image_raw):  camera:=false
```

Enroll a person (exactly one face in view):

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

All parameters and their defaults are in [`config/params.yaml`](face_attendance/config/params.yaml).
Enrolled faces are stored in `~/.ros/face_attendance/faces/`; the `.pickle` files from the standalone app can be
copied there and load as-is.

## How it works

- **Detection:** RetinaFace SSD (Caffe model, OpenCV DNN). Returns every face, not only the most confident one.
- **Recognition:** 128-d dlib embeddings via `face_recognition`, computed only for detected boxes; nearest enrolled
  face within `match_tolerance` (default 0.6).
- **Anti-spoofing:** ensemble of two MiniFASNet models from
  [Silent-Face-Anti-Spoofing](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing), on crops at two scales
  around each face. Models are loaded once at start-up.
- **Decision:** a person is logged after `min_consecutive_frames` (default 5) frames in a row where they are both
  recognized and live, then not again for `cooldown_s` (default 5 min). A single spoofed or misrecognized frame
  cannot log anyone.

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
