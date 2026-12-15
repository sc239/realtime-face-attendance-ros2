#!/usr/bin/env python3
"""Pipeline latency from receive times, matched by header stamp.

Run next to a running pipeline (normally via scripts/run_latency.sh, which also starts the pipeline and
plays a bag). Listens to the camera images, `faces` (face_recognition output) and `faces_verified`
(anti_spoofing output). All three carry the camera frame's header stamp, so for each stamp:

    recognition = faces received          - image received
    anti-spoofing = faces_verified received - faces received
    end to end    = faces_verified received - image received

Receive times are taken in this one process with one clock, so no clock sync between nodes is needed. The
numbers include waiting in queues, not only compute. A stamp can repeat when a bag is played with --loop;
each message is matched with the latest earlier message of the same stamp.

Images are read without deserializing (only the stamp is unpacked from the CDR bytes), so listening to a
30 Hz camera adds almost no CPU load.

    python3 scripts/latency_bench.py /clips/latency/run1 --warmup 30 --duration 60

Writes <prefix>_events.csv (one row per received message) and <prefix>_summary.txt, and prints the summary.
"""
import argparse
import csv
import os
import struct
import subprocess
import sys
import time
from typing import Dict, List, Optional

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

from face_attendance_interfaces.msg import FaceResultArray


def stamp_from_cdr(data: bytes) -> int:
    """Header stamp (ns) of a serialized message whose first field is std_msgs/Header."""
    sec, nsec = struct.unpack_from('<iI', data, 4)   # 4-byte CDR encapsulation header first
    return sec * 1_000_000_000 + nsec


class Listener(Node):
    def __init__(self, image_topic: str, faces_topic: str, verified_topic: str):
        super().__init__('latency_bench')
        self.events: List[tuple] = []   # (topic, stamp_ns, recv_s, n_faces)
        self.identified: List[tuple] = []   # faces messages: (recv_s, faces identified on that frame, reused)
        self.topics = [image_topic, faces_topic, verified_topic]
        self.create_subscription(Image, image_topic, self._on_image, qos_profile_sensor_data, raw=True)
        self.create_subscription(FaceResultArray, faces_topic, lambda m: self._on_faces('faces', m), 50)
        self.create_subscription(FaceResultArray, verified_topic, lambda m: self._on_faces('verified', m), 50)

    def publishers(self) -> Dict[str, int]:
        return {t: self.count_publishers(t) for t in self.topics}

    def _on_image(self, data: bytes):
        self.events.append(('image', stamp_from_cdr(data), time.monotonic(), -1))

    def _on_faces(self, topic: str, msg: FaceResultArray):
        stamp = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
        now = time.monotonic()
        self.events.append((topic, stamp, now, len(msg.faces)))
        ages = [getattr(f, 'identity_age_s', None) for f in msg.faces]
        if topic == 'faces' and None not in ages:   # older pipelines do not report it
            self.identified.append((now, sum(a <= 0.0 for a in ages), sum(a > 0.0 for a in ages)))


MAX_MATCH_S = 10.0   # a looped bag repeats stamps every pass; older matches belong to an earlier pass


def match_latest(events: List[tuple], source: str, target: str) -> Dict[int, float]:
    """For each `target` event index: time since the latest earlier `source` event with the same stamp.

    Matches older than MAX_MATCH_S are dropped (the source of this pass was not received)."""
    last: Dict[int, float] = {}
    out: Dict[int, float] = {}
    for i, (topic, stamp, recv, _) in enumerate(events):
        if topic == source:
            last[stamp] = recv
        elif topic == target and stamp in last and recv - last[stamp] <= MAX_MATCH_S:
            out[i] = recv - last[stamp]
    return out


def stats(values: List[float]) -> str:
    if not values:
        return f'{"-":>8} {"-":>8} {"-":>8} {0:6d}'
    v = 1000.0 * np.asarray(values)
    return f'{np.percentile(v, 50):8.0f} {np.percentile(v, 95):8.0f} {v.max():8.0f} {len(v):6d}'


def read_offered(path: str) -> List[float]:
    """Send times (monotonic seconds) from the log of paced_play.py; a half-written last line is ignored."""
    with open(path) as f:
        rows = [line.split(',') for line in f.read().split('\n')[1:-1]]
    return [float(sent) for _, sent in rows]


def reuse_line(identified: List[tuple], t_from: float, t_to: float) -> str:
    """Embeddings (faces identified on their own frame) per second, and the share of faces with a reused name."""
    rows = [r for r in identified if t_from <= r[0] < t_to]
    if not rows:
        return 'reuse: not reported by this pipeline (no identity_age_s in the faces messages)'
    fresh, reused = sum(r[1] for r in rows), sum(r[2] for r in rows)
    share = f'{100.0 * reused / (fresh + reused):.1f} %' if fresh + reused else '-'
    return (f'reuse: {fresh} faces embedded ({fresh / (t_to - t_from):.2f} per s), {reused} of {fresh + reused} faces '
            f'with a reused name ({share}), in {len(rows)} faces messages')


def summarize(events: List[tuple], t_from: float, t_to: float, header: Dict[str, str],
              offered: Optional[List[float]] = None, identified: Optional[List[tuple]] = None) -> str:
    """Latency table over the events received in [t_from, t_to) (monotonic seconds).

    `offered`: send times of the player, if known. The images seen here can be fewer (best-effort loss)."""
    events = sorted(events, key=lambda e: e[2])
    recog = match_latest(events, 'image', 'faces')
    anti = match_latest(events, 'faces', 'verified')
    e2e = match_latest(events, 'image', 'verified')

    def pick(latencies: Dict[int, float], with_face: Optional[bool]) -> List[float]:
        out = []
        for i, lat in latencies.items():
            _, _, recv, n = events[i]
            if not (t_from <= recv < t_to):
                continue
            if with_face is None or (n > 0) == with_face:
                out.append(lat)
        return out

    window = t_to - t_from
    count = {t: sum(1 for e in events if e[0] == t and t_from <= e[2] < t_to)
             for t in ('image', 'faces', 'verified')}
    unmatched = sum(1 for i, e in enumerate(events)
                    if e[0] == 'faces' and t_from <= e[2] < t_to and i not in recog)
    lines = [f'{k}: {v}' for k, v in header.items()]
    lines.append(f'window: {window:.1f} s after {header.get("warmup_s", "?")} s warm-up')
    lines.append(f'messages: images {count["image"]} ({count["image"] / window:.1f} Hz), '
                 f'faces {count["faces"]} ({count["faces"] / window:.1f} Hz), '
                 f'faces_verified {count["verified"]} ({count["verified"] / window:.1f} Hz)')
    if offered is not None:
        n = sum(1 for t in offered if t_from <= t < t_to)
        if n:
            lines.append(f'offered: {n} images by the player ({n / window:.1f} Hz); received by this listener '
                         f'{count["image"]} ({100.0 * count["image"] / n:.1f} %), processed by recognition '
                         f'{count["faces"]} ({100.0 * count["faces"] / n:.1f} %) at {count["faces"] / window:.1f} Hz, '
                         f'by anti-spoofing {count["verified"]} ({100.0 * count["verified"] / n:.1f} %) at '
                         f'{count["verified"] / window:.1f} Hz')
    elif count['image']:
        lines.append(f'processed: {count["faces"]} of {count["image"]} images by recognition '
                     f'({100.0 * count["faces"] / count["image"]:.1f} %), {count["verified"]} of {count["faces"]} '
                     f'faces messages by anti-spoofing')
    if identified is not None:
        lines.append(reuse_line(identified, t_from, t_to))
    if unmatched:
        lines.append(f'note: {unmatched} faces messages had no image seen by this listener within '
                     f'{MAX_MATCH_S:g} s (best-effort loss)')
    lines.append('')
    lines.append('latency ms (receive to receive)   |      p50      p95      max      n')
    for label, lat in (('recognition', recog), ('anti-spoofing', anti), ('end to end', e2e)):
        for kind, wf in (('all', None), ('with a face', True), ('no face', False)):
            lines.append(f'{label + ", " + kind:33} | {stats(pick(lat, wf))}')
    return '\n'.join(lines)


def machine_state() -> str:
    """Free memory, swap in use and load average (memory pressure makes every number slower)."""
    info = {}
    try:
        with open('/proc/meminfo') as f:
            for line in f:
                key, value = line.split(':', 1)
                info[key] = int(value.split()[0]) // 1024   # MiB
        with open('/proc/loadavg') as f:
            load = ' '.join(f.read().split()[:3])
    except (OSError, ValueError):
        return 'unknown'
    swap = info.get('SwapTotal', 0) - info.get('SwapFree', 0)
    return f'MemAvailable {info.get("MemAvailable", "?")} MiB, swap used {swap} MiB, load {load}'


def commit_of(path: str) -> str:
    try:
        sha = subprocess.run(['git', '-c', 'safe.directory=*', '-C', path, 'rev-parse', '--short', 'HEAD'],
                             capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(['git', '-c', 'safe.directory=*', '-C', path, 'status', '--porcelain',
                                '--untracked-files=no'], capture_output=True, text=True).stdout.strip()
        return sha + (' (with uncommitted changes)' if dirty else '')
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out_prefix')
    p.add_argument('--warmup', type=float, default=30.0, help='seconds after the first image before measuring')
    p.add_argument('--duration', type=float, default=60.0, help='seconds to measure')
    p.add_argument('--image-topic', default='/camera/image_raw')
    p.add_argument('--faces-topic', default='/face_attendance/faces')
    p.add_argument('--verified-topic', default='/face_attendance/faces_verified')
    p.add_argument('--first-image-timeout', type=float, default=120.0)
    p.add_argument('--note', default='', help='free text for the summary header (input, parameters)')
    p.add_argument('--node-setting', default='', help='setting reported by the running node, for the header')
    p.add_argument('--pipeline-commit', default='', help='commit of the pipeline code, if not this checkout')
    p.add_argument('--offered-log', default='', help='log of paced_play.py, to report the offered rate')
    a = p.parse_args(argv)

    state_before = machine_state()
    rclpy.init()
    node = Listener(a.image_topic, a.faces_topic, a.verified_topic)
    start = time.monotonic()
    first = None
    publishers = None
    while rclpy.ok():
        rclpy.spin_once(node, timeout_sec=0.1)
        now = time.monotonic()
        if first is None:
            first = next((e[2] for e in node.events if e[0] == 'image'), None)
            if first is None and now - start > a.first_image_timeout:
                print(f'No image on {a.image_topic} within {a.first_image_timeout:.0f} s', file=sys.stderr)
                return 1
        elif now >= first + a.warmup + a.duration:
            break
        elif publishers is None and now >= first + 5.0:
            publishers = node.publishers()
    node.destroy_node()
    rclpy.shutdown()

    here = os.path.dirname(os.path.realpath(__file__))
    header = {
        'pipeline commit': a.pipeline_commit or commit_of(here),
        'script commit': commit_of(here),
        'note': a.note,
        'node reports': a.node_setting or 'not checked',
        'warmup_s': f'{a.warmup:g}',
        'machine at start': state_before,
        'machine at end': machine_state(),
        'publishers': ', '.join(f'{t} {n}' for t, n in (publishers or {}).items()),
    }
    if publishers and any(n != 1 for n in publishers.values()):
        header['WARNING'] = ('every topic should have exactly 1 publisher; '
                             'another pipeline or bag player is running')
    t_from, t_to = first + a.warmup, first + a.warmup + a.duration
    offered = read_offered(a.offered_log) if a.offered_log else None
    text = summarize(node.events, t_from, t_to, header, offered, node.identified)
    os.makedirs(os.path.dirname(os.path.abspath(a.out_prefix)) or '.', exist_ok=True)
    with open(a.out_prefix + '_events.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['topic', 'stamp_ns', 'recv_s', 'faces'])
        for topic, stamp, recv, n in node.events:
            w.writerow([topic, stamp, f'{recv - first:.6f}', n])
    with open(a.out_prefix + '_summary.txt', 'w') as f:
        f.write(text + '\n')
    print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
