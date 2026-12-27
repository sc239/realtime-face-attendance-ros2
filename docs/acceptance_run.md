# Acceptance run before `v2.1.0` (checklist, not yet run)

For one person on one machine, after the hold-out clips (D80, D95). Method D97. It checks, live, what the offline
experiments cannot: the camera path, the enrol service, the attacks we have, two faces, ten minutes of running and a
restart. Acceptance rules are fixed by the reviewer before the run; this file only says how to run it.

The summariser `scripts/acceptance_summary.py` is on branch `h34-acceptance` (an unmerged pull request): it prints
counts, first-log times, rates, CPU and memory, and writes no image and no embedding. Copy its printed output into the
report; nothing else leaves the machine.

Where each command runs (as in [running-tests.md](running-tests.md)):

| Label | Where |
|---|---|
| WIN | Windows PowerShell on the camera laptop |
| HOST | a terminal on the Linux host |
| BOX | inside the container: `docker exec -it fa bash`, then `source /ws/install/setup.bash` |

Terminals:
- B (BOX): the launch;
- C (BOX): marks and service calls;
- D (BOX): `ros2 topic hz` and the CPU sampler;
- A (HOST): the stream receiver.

## 0. A separate data folder and the image

Your real data (`~/fa_data`) is not used. Everything of this run goes to `~/fa_accept`, deleted at the end.

1. HOST, get the branch into its own folder (the main clone is not touched):
   ```bash
   cd ~/Attendance-system-with-Face-Spoofing-Detection
   git fetch origin
   git worktree add ~/fa_accept_src origin/h34-acceptance
   ```
   For: the code under test is pull request #46 (tolerant streak, off by default) plus the summariser.
2. HOST, only if your message approved OpenBLAS for this run:
   ```bash
   git -C ~/fa_accept_src merge --no-edit origin/h34-openblas
   ```
   For: OpenBLAS (D98) is to be merged only together with #46, so it is tested together.
3. HOST, build the image from that folder (several minutes, it compiles dlib):
   ```bash
   docker build -f ~/fa_accept_src/docker/Dockerfile.dev -t fa-accept ~/fa_accept_src/docker/
   ```
   For: a fresh image from the branch, not the `fa-dev` image of earlier experiments.
4. HOST: `mkdir -p ~/fa_accept`
5. HOST, clean slate: `~/fa_accept_src/scripts/check_clean.sh`. It must print `Clean: ...`.
6. HOST, terminal A: `~/fa_accept_src/scripts/stream_receive.sh`
7. WIN: `.\scripts\stream_windows.ps1 -ReceiverIp <linux-ip> -Camera "<camera-name>"`. Terminal A must show `frame=`
   lines at about 30 fps.
8. HOST, start the container on the new image with the separate data folder (this terminal becomes B):
   ```bash
   FA_DATA=$HOME/fa_accept IMAGE=fa-accept ~/fa_accept_src/scripts/dev_container.sh
   ```
9. BOX (B):
   ```bash
   cd /ws && colcon build --symlink-install && source install/setup.bash
   git -C /ws/src/repo log --oneline -1
   update-alternatives --display libblas.so.3-x86_64-linux-gnu | head -3
   ```
   For: write down the commit and the BLAS in use (reference BLAS, or OpenBLAS after step 2).

## 1. Launch and settings

1. BOX (B):
   ```bash
   ros2 launch face_attendance attendance.launch.py video_device:=/dev/video10 view:=true 2>&1 | tee /root/.ros/face_attendance/launch.log
   ```
   Good: `0 enrolled face(s)`, no `ERROR`, no `No images received`.
2. BOX (C), the candidate vote and a zero cooldown for the run:
   ```bash
   ros2 param set /face_attendance/attendance_manager max_not_live_share 0.2
   ros2 param get /face_attendance/attendance_manager max_not_live_run_s
   ros2 param set /face_attendance/attendance_manager cooldown_s 0.0
   ```
   For: X 0.20 and G 0.5 s is the frozen cell (D95). A cooldown of 0 makes each step count its own events (with the
   shipped 300 s, an attack right after a genuine log of the same person would be hidden). Write both changes down.
3. BOX (C), define the marks command once in each BOX terminal that uses it:
   ```bash
   mark() { python3 /ws/src/repo/scripts/acceptance_summary.py mark "$1"; }
   ```

## 2. Steps

Each step: run `mark <step>` in C, then do the action for about 30 s, then leave the camera's view. Only the people
named are in view.

| # | `mark` | Action | Expected |
|---|---|---|---|
| 1 | `enrol_P0` | P0 alone, 0.6 to 1 m, facing the camera. BOX (C): `ros2 service call /face_attendance/enroll_face face_attendance_interfaces/srv/EnrollFace "{name: 'P0'}"` | `success: true` |
| 2 | `enrol_P1` | P1 alone, the same. The same call with `{name: 'P1'}` | `success: true`; note any "also close to" warning |
| 3 | `P0` | P0 walks in from the door and sits down | P0 logged, no P1 |
| 4 | `P1` | P1 the same | P1 logged, no P0 |
| 5 | `photo` | A printed photo of P0, held by a hand, P0's own face out of view | no event |
| 6 | `ipad_close` | A video of P0 on the iPad, held close to the camera | no event |
| 7 | `ipad_fullframe` | The same video, iPad filling the picture | no event expected; a known limitation (README), record what happens |
| 8 | `stranger` | A person who is not enrolled (with their consent; nothing of them is stored except counts) | no event |
| 9 | `two_faces` | P0 and P1 together | both logged, neither as the other |
| 10 | `transport` | P0 in view. BOX (D), one after the other, 20 s each: | rates written to three files |

Commands for step 10, BOX (D):

```bash
timeout 20 ros2 topic hz /camera/image_raw | tee /root/.ros/face_attendance/hz_camera.txt
timeout 20 ros2 topic hz /face_attendance/faces | tee /root/.ros/face_attendance/hz_faces.txt
timeout 20 ros2 topic hz /face_attendance/faces_verified | tee /root/.ros/face_attendance/hz_verified.txt
```

The transport check exists because in the bag set-up 19 to 66 % of the images were lost before the nodes (E52b, D92),
and the live path has never been measured. If the camera topic shows about 30 Hz and the node outputs show much less
than the processing rate, images are lost in between.

## 3. Soak and restart

1. BOX (C): `mark soak`. P0 stays in view, working normally, for 10 minutes.
2. BOX (D), at the same time:
   ```bash
   python3 /ws/src/repo/scripts/acceptance_summary.py sample --seconds 600 --out /root/.ros/face_attendance/soak_cpu.csv
   ```
   For: CPU (cores) and memory per node over 10 minutes; memory that keeps growing is a leak.
3. BOX (B): Ctrl+C the launch, then start it again with `tee -a` (appends to the same log):
   ```bash
   ros2 launch face_attendance attendance.launch.py video_device:=/dev/video10 view:=true 2>&1 | tee -a /root/.ros/face_attendance/launch.log
   ```
   Then BOX (C): `mark restart`, and set the parameters of section 1 step 2 again (a restart loads the defaults).
   Expected: `2 enrolled face(s)`, P0 logged again.

## 4. Numbers

BOX (C):

```bash
python3 /ws/src/repo/scripts/acceptance_summary.py report --db /root/.ros/face_attendance/attendance.db \
  --cpu /root/.ros/face_attendance/soak_cpu.csv \
  --hz camera=/root/.ros/face_attendance/hz_camera.txt faces=/root/.ros/face_attendance/hz_faces.txt verified=/root/.ros/face_attendance/hz_verified.txt \
  --log /root/.ros/face_attendance/launch.log
```

Copy the printed lines, plus the commit, the BLAS line of section 0 step 9 and the parameter changes, into the
report. Then stop the launch (Ctrl+C), `exit` the container, and on HOST:

```bash
rm -rf ~/fa_accept
git -C ~/Attendance-system-with-Face-Spoofing-Detection worktree remove ~/fa_accept_src
```

For: `~/fa_accept` holds the two enrolled embeddings and the attendance log of the run. P1's data is deleted with
it, as agreed.
