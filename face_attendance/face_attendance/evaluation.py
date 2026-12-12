"""Offline evaluation: run the pipeline's detection, recognition and liveness code on every frame of a
recording, in lock-step, without ROS spinning. Used by the eval_clip command.

Results are written so thresholds can be changed afterwards without running the models again:
  * the detector runs at a low confidence (`eval_confidence`) and every box keeps its score,
  * every face keeps its nearest enrolled name and distance, whatever the tolerance,
  * every face keeps its liveness score.
Applying `detector_confidence`, `match_tolerance` and `liveness_threshold` to those rows gives exactly the
decisions the nodes would make with the same settings on the same frames.
"""
import csv
import glob
import math
import os
import statistics
import time
from dataclasses import dataclass
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from .attendance import TemporalVoter
from .recognizer import UNKNOWN

IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.bmp')
WIDTH_BINS = [(0, 75), (75, 85), (85, 95), (95, 105), (105, 115), (115, 140), (140, 175), (175, 10000)]

RESULT_FIELDS = ['frame', 't_s', 'face', 'x', 'y', 'w', 'h', 'det_score',
                 'nearest', 'match_distance', 'liveness']
TIMING_FIELDS = ['frame', 'faces', 'detect_ms', 'embed_ms', 'liveness_ms']


# ---------------------------------------------------------------- frame sources

def iter_frames(path: str, topic: str = '/camera/image_raw',
                every: int = 1) -> Iterator[Tuple[int, float, np.ndarray]]:
    """Yield (frame index, time in s from the first frame, BGR image) from a video, image, folder or bag.

    Frame indices count every frame of the input, also the ones skipped by `every`.
    """
    if os.path.isdir(path) and os.path.exists(os.path.join(path, 'metadata.yaml')):
        source = _bag_frames(path, topic)
    elif os.path.isdir(path):
        source = _image_files(sorted(f for f in glob.glob(os.path.join(path, '*'))
                                     if f.lower().endswith(IMAGE_EXTENSIONS)))
    elif path.lower().endswith(IMAGE_EXTENSIONS):
        source = _image_files([path])
    else:
        source = _video_frames(path)
    for index, t, bgr in source:
        if index % every == 0:
            yield index, t, bgr


def _image_files(files: Sequence[str]):
    if not files:
        raise FileNotFoundError('no image files found')
    for i, f in enumerate(files):
        bgr = cv2.imread(f)
        if bgr is None:
            raise IOError(f'cannot read {f}')
        yield i, float(i), bgr


def _video_frames(path: str):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise IOError(f'cannot open {path}')
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    i = 0
    try:
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            yield i, i / fps, bgr
            i += 1
    finally:
        cap.release()


def _bag_frames(path: str, topic: str):
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from sensor_msgs.msg import Image

    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=path, storage_id=''),
                rosbag2_py.ConverterOptions('cdr', 'cdr'))
    reader.set_filter(rosbag2_py.StorageFilter(topics=[topic]))
    i, t0 = 0, None
    while reader.has_next():
        _, data, _ = reader.read_next()
        msg = deserialize_message(data, Image)
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        t0 = stamp if t0 is None else t0
        yield i, stamp - t0, image_msg_to_bgr(msg)
        i += 1
    if i == 0:
        raise ValueError(f'no messages on {topic} in {path}')


def image_msg_to_bgr(msg) -> np.ndarray:
    """sensor_msgs/Image to BGR, the same result as cv_bridge with desired_encoding='bgr8'."""
    channels = {'rgb8': 3, 'bgr8': 3, 'mono8': 1}.get(msg.encoding)
    if channels is None:
        from cv_bridge import CvBridge
        return CvBridge().imgmsg_to_cv2(msg, desired_encoding='bgr8')
    buf = np.frombuffer(bytes(msg.data), np.uint8).reshape(msg.height, msg.step)
    img = buf[:, :msg.width * channels].reshape(msg.height, msg.width, channels)
    if msg.encoding == 'rgb8':
        return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    if msg.encoding == 'mono8':
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return img.copy()


# ---------------------------------------------------------------- per-frame evaluation

class FrameEvaluator:
    """Detection, recognition and liveness on one frame, exactly as the nodes compute them.

    detector: FaceDetector with its threshold set to the low evaluation confidence.
    encoder, database: FaceEncoder and FaceDatabase, or None to skip recognition.
    classifier: LivenessClassifier.
    """

    def __init__(self, detector, encoder, database, classifier):
        self.detector = detector
        self.encoder = encoder
        self.database = database
        self.classifier = classifier

    def evaluate(self, bgr: np.ndarray):
        """Returns (faces, timing): faces is a list of dicts with RESULT_FIELDS minus frame/t_s/face."""
        t0 = time.perf_counter()
        boxes = self.detector.detect(bgr)
        t1 = time.perf_counter()
        nearest = [(UNKNOWN, -1.0)] * len(boxes)
        if self.encoder is not None and boxes:
            embeddings = self.encoder.encode(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), boxes)
            nearest = [self.database.closest(e) or (UNKNOWN, -1.0) for e in embeddings]
        t2 = time.perf_counter()
        scores = self.classifier.score(bgr, boxes)
        t3 = time.perf_counter()

        faces = [{'x': b.x, 'y': b.y, 'w': b.w, 'h': b.h, 'det_score': b.score,
                  'nearest': name, 'match_distance': dist, 'liveness': score}
                 for b, (name, dist), score in zip(boxes, nearest, scores)]
        timing = {'faces': len(boxes), 'detect_ms': 1000 * (t1 - t0),
                  'embed_ms': 1000 * (t2 - t1), 'liveness_ms': 1000 * (t3 - t2)}
        return faces, timing


def run(frames: Iterable[Tuple[int, float, np.ndarray]], evaluator: FrameEvaluator,
        results_csv: str, timing_csv: str, header: Dict[str, str], progress=None) -> int:
    """Evaluate every frame and write the results and timing CSV files. Returns the number of frames.

    Results get one row per face plus one row (face = -1) per frame without a face. They only depend
    on the input and the models, so the same input gives an identical results file. Timing goes to
    its own file because it changes from run to run.
    """
    n = 0
    with open(results_csv, 'w', newline='') as rf, open(timing_csv, 'w', newline='') as tf:
        for key, value in header.items():
            rf.write(f'# {key}: {value}\n')
        results = csv.writer(rf)
        timing = csv.writer(tf)
        results.writerow(RESULT_FIELDS)
        timing.writerow(TIMING_FIELDS)
        for index, t, bgr in frames:
            faces, tm = evaluator.evaluate(bgr)
            if not faces:
                results.writerow([index, f'{t:.4f}', -1] + [''] * (len(RESULT_FIELDS) - 3))
            for k, f in enumerate(faces):
                results.writerow([index, f'{t:.4f}', k, f['x'], f['y'], f['w'], f['h'],
                                  f'{f["det_score"]:.6f}', f['nearest'],
                                  f'{f["match_distance"]:.6f}', f'{f["liveness"]:.6f}'])
            timing.writerow([index, tm['faces'], f'{tm["detect_ms"]:.2f}', f'{tm["embed_ms"]:.2f}',
                             f'{tm["liveness_ms"]:.2f}'])
            n += 1
            if progress:
                progress(n, index, t)
    return n


# ---------------------------------------------------------------- reading results back

@dataclass
class Face:
    w: int
    det_score: float
    nearest: str
    match_distance: float
    liveness: float


@dataclass
class Frame:
    index: int
    t: float
    faces: List[Face]


def read_results(path: str) -> Tuple[Dict[str, str], List[Frame]]:
    """Read a results CSV into its header (the '# key: value' lines) and the frames in order."""
    header: Dict[str, str] = {}
    frames: List[Frame] = []
    with open(path, newline='') as f:
        lines = []
        for line in f:
            if line.startswith('#'):
                key, _, value = line[1:].partition(':')
                header[key.strip()] = value.strip()
            else:
                lines.append(line)
    for row in csv.DictReader(lines):
        index = int(row['frame'])
        if not frames or frames[-1].index != index:
            frames.append(Frame(index, float(row['t_s']), []))
        if int(row['face']) >= 0:
            frames[-1].faces.append(Face(int(row['w']), float(row['det_score']), row['nearest'],
                                         float(row['match_distance']), float(row['liveness'])))
    return header, frames


# ---------------------------------------------------------------- decisions and summaries

@dataclass
class Settings:
    detector_confidence: float = 0.6
    match_tolerance: float = 0.6
    liveness_threshold: float = 0.5
    min_consecutive: int = 5
    max_gap_s: float = 1.0
    cooldown_s: float = 300.0


def decide(face: Face, s: Settings) -> Tuple[str, bool]:
    """(identity, is_live) as the nodes would publish them."""
    known = face.nearest != UNKNOWN and 0.0 <= face.match_distance <= s.match_tolerance
    return (face.nearest if known else UNKNOWN), face.liveness >= s.liveness_threshold


def kept(frame: Frame, s: Settings) -> List[Face]:
    """Faces the node would report at `s.detector_confidence`."""
    return [f for f in frame.faces if f.det_score >= s.detector_confidence]


def _bin_label(lo: int, hi: int) -> str:
    if lo == 0:
        return f'<{hi}'
    if hi >= 10000:
        return f'>={lo}'
    return f'{lo}-{hi}'


def width_table(frames: Sequence[Frame], s: Settings) -> List[Dict[str, object]]:
    """Per face-width bin: faces, live count, liveness median, match distance median and max."""
    table = []
    for lo, hi in WIDTH_BINS:
        faces = [f for fr in frames for f in kept(fr, s) if lo <= f.w < hi]
        if not faces:
            continue
        live = sum(1 for f in faces if decide(f, s)[1])
        dists = [f.match_distance for f in faces if f.match_distance >= 0]
        ids: Dict[str, int] = {}
        for f in faces:
            name = decide(f, s)[0]
            ids[name] = ids.get(name, 0) + 1
        table.append({
            'bin': _bin_label(lo, hi), 'faces': len(faces), 'live': live,
            'liveness_median': statistics.median(f.liveness for f in faces),
            'match_median': statistics.median(dists) if dists else None,
            'match_max': max(dists) if dists else None,
            'identities': ids,
        })
    return table


def segment(frames: Sequence[Frame], from_s: Optional[float] = None, to_s: Optional[float] = None) -> List[Frame]:
    """Frames with from_s <= t < to_s (either limit may be None)."""
    return [fr for fr in frames
            if (from_s is None or fr.t >= from_s) and (to_s is None or fr.t < to_s)]


def time_table(frames: Sequence[Frame], s: Settings, bin_s: float) -> List[Dict[str, object]]:
    """Per time bin of bin_s seconds: frames, empty frames, faces, live count, liveness and width medians."""
    bins: Dict[int, List[Frame]] = {}
    for fr in frames:
        bins.setdefault(int(math.floor(fr.t / bin_s + 1e-9)), []).append(fr)
    table = []
    for k in sorted(bins):
        frs = bins[k]
        faces = [f for fr in frs for f in kept(fr, s)]
        table.append({
            'start': k * bin_s, 'end': (k + 1) * bin_s, 'frames': len(frs),
            'empty': sum(1 for fr in frs if not kept(fr, s)),
            'faces': len(faces), 'live': sum(1 for f in faces if decide(f, s)[1]),
            'liveness_median': statistics.median(f.liveness for f in faces) if faces else None,
            'width_median': statistics.median(f.w for f in faces) if faces else None,
        })
    return table


def subsample(frames: Sequence[Frame], fps: Optional[float]) -> List[Frame]:
    """Keep frames at most `fps` per second (all frames if fps is None), to mimic a slower pipeline.

    Slots lie on a fixed grid from the first frame, with a 1 ms tolerance for the rounded times in the
    CSV, so 15 fps from a 30 fps clip keeps every 2nd frame and 3 fps every 10th.
    """
    if not fps or not frames:
        return list(frames)
    period, eps = 1.0 / fps, 1e-3
    out, next_t = [], frames[0].t
    for fr in frames:
        if fr.t >= next_t - eps:
            out.append(fr)
            while next_t <= fr.t + eps:
                next_t += period
    return out


def simulate_voter(frames: Sequence[Frame], s: Settings) -> List[Dict[str, object]]:
    """Feed the frames into TemporalVoter. Returns events with the delay since their streak began.

    The delay is measured from the first frame of the unbroken run of recognized, live frames that
    led to the event, so it shows how long a person must be in view before being logged.
    """
    voter = TemporalVoter(s.min_consecutive, s.max_gap_s, s.cooldown_s)
    streak_start: Dict[str, float] = {}
    last_seen: Dict[str, float] = {}
    events = []
    for fr in frames:
        observations = [decide(f, s) for f in kept(fr, s)]
        live = {n for n, is_live in observations if is_live and n != UNKNOWN}
        for name in live:
            if name not in streak_start or fr.t - last_seen[name] > s.max_gap_s:
                streak_start[name] = fr.t
            last_seen[name] = fr.t
        for name in list(streak_start):
            if name not in live:
                del streak_start[name]
                del last_seen[name]
        for name in voter.update(fr.t, observations):
            events.append({'identity': name, 't': fr.t, 'frame': fr.index,
                           'delay_s': fr.t - streak_start[name]})
    return events


def percentile(values: Sequence[float], q: float) -> float:
    return float(np.percentile(np.asarray(values, dtype=float), q)) if values else float('nan')


def read_timing(path: str, frame_indices: Optional[set] = None) -> Dict[str, List[float]]:
    """Per-stage ms lists, split into frames with and without a face (only `frame_indices` if given)."""
    out: Dict[str, List[float]] = {}
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            if frame_indices is not None and int(row['frame']) not in frame_indices:
                continue
            kind = 'face' if int(row['faces']) > 0 else 'no_face'
            for stage in ('detect_ms', 'embed_ms', 'liveness_ms'):
                out.setdefault(f'{stage}:{kind}', []).append(float(row[stage]))
    return out


def format_summary(header: Dict[str, str], frames: Sequence[Frame], s: Settings,
                   voter_fps: Optional[float] = None, timing: Optional[Dict[str, List[float]]] = None,
                   by_time: Optional[float] = None, from_s: Optional[float] = None,
                   to_s: Optional[float] = None) -> str:
    """Summary text. `frames` should already be cut to [from_s, to_s); the limits are only printed."""
    lines = []
    lines.append(f'input: {header.get("input", "?")}   commit: {header.get("commit", "?")}')
    lines.append(f'settings: detector_confidence {s.detector_confidence}, match_tolerance {s.match_tolerance}, '
                 f'liveness_threshold {s.liveness_threshold}, enrolled: {header.get("enrolled", "?")}')
    if from_s is not None or to_s is not None:
        lo = 'start' if from_s is None else f'{from_s:g} s'
        hi = 'end' if to_s is None else f'{to_s:g} s'
        lines.append(f'segment: {lo} to {hi} only')
    empty = sum(1 for fr in frames if not kept(fr, s))
    lines.append(f'frames: {len(frames)}, with no face: {empty} of {len(frames)} '
                 f'({100.0 * empty / max(len(frames), 1):.1f} %)')
    lines.append('')
    lines.append('face width px | faces | judged live    | liveness median | match median | match max | identities')
    for r in width_table(frames, s):
        ids = ', '.join(f'{k} {v}' for k, v in sorted(r['identities'].items()))
        mm = '-' if r['match_median'] is None else f'{r["match_median"]:.3f}'
        mx = '-' if r['match_max'] is None else f'{r["match_max"]:.3f}'
        lines.append(f'{r["bin"]:>13} | {r["faces"]:5d} | {r["live"]:4d} ({100.0 * r["live"] / r["faces"]:5.1f} %) '
                     f'| {r["liveness_median"]:15.3f} | {mm:>12} | {mx:>9} | {ids}')
    if by_time:
        lines.append('')
        lines.append('time s        | frames | no face | faces | judged live    | liveness median | width median')
        for r in time_table(frames, s, by_time):
            span = f'{r["start"]:g}-{r["end"]:g}'
            if r['faces']:
                live = f'{r["live"]:4d} ({100.0 * r["live"] / r["faces"]:5.1f} %)'
                med = f'{r["liveness_median"]:15.3f} | {r["width_median"]:12.0f}'
            else:
                live, med = f'{"-":>14}', f'{"-":>15} | {"-":>12}'
            lines.append(f'{span:>13} | {r["frames"]:6d} | {r["empty"]:7d} | {r["faces"]:5d} | {live} | {med}')
    lines.append('')
    voter_frames = subsample(frames, voter_fps)
    rate = f'{voter_fps:g} fps' if voter_fps else 'every frame'
    events = simulate_voter(voter_frames, s)
    lines.append(f'voter ({s.min_consecutive} in a row, max gap {s.max_gap_s} s, cooldown {s.cooldown_s} s, '
                 f'{rate}, {len(voter_frames)} frames): {len(events)} event(s)')
    for e in events:
        lines.append(f'  {e["identity"]} at {e["t"]:.2f} s (frame {e["frame"]}), '
                     f'{e["delay_s"]:.2f} s after its live streak began')
    if timing:
        lines.append('')
        lines.append('ms per frame      | with a face: p50 / p95 (n) | no face: p50 / p95 (n)')
        for stage in ('detect_ms', 'embed_ms', 'liveness_ms'):
            parts = []
            for kind in ('face', 'no_face'):
                v = timing.get(f'{stage}:{kind}', [])
                parts.append(f'{percentile(v, 50):7.1f} / {percentile(v, 95):7.1f} ({len(v)})' if v else '-')
            lines.append(f'{stage:17} | {parts[0]:>26} | {parts[1]:>22}')
    return '\n'.join(lines)
