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
from dataclasses import dataclass, replace
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple, Union

import cv2
import numpy as np

from .attendance import Observation, TemporalVoter
from .detector import Box
from .identity_cache import Identity, IdentityCache
from .liveness import is_too_far
from .recognizer import UNKNOWN

IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.bmp')
WIDTH_BINS = [(0, 40), (40, 55), (55, 65), (65, 75), (75, 85), (85, 95), (95, 105), (105, 115), (115, 140),
              (140, 175), (175, 10000)]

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
        """Returns (faces, timing): faces is a list of dicts with RESULT_FIELDS minus frame/t_s/face,
        plus the embedding (None without recognition)."""
        t0 = time.perf_counter()
        boxes = self.detector.detect(bgr)
        t1 = time.perf_counter()
        nearest = [(UNKNOWN, -1.0)] * len(boxes)
        embeddings = [None] * len(boxes)
        if self.encoder is not None and boxes:
            embeddings = self.encoder.encode(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), boxes)
            nearest = [self.database.closest(e) or (UNKNOWN, -1.0) for e in embeddings]
        t2 = time.perf_counter()
        scores = self.classifier.score(bgr, boxes)
        t3 = time.perf_counter()

        faces = [{'x': b.x, 'y': b.y, 'w': b.w, 'h': b.h, 'det_score': b.score,
                  'nearest': name, 'match_distance': dist, 'liveness': score,
                  'embedding': emb}
                 for b, (name, dist), score, emb in zip(boxes, nearest, scores, embeddings)]
        timing = {'faces': len(boxes), 'detect_ms': 1000 * (t1 - t0),
                  'embed_ms': 1000 * (t2 - t1), 'liveness_ms': 1000 * (t3 - t2)}
        return faces, timing


def run(frames: Iterable[Tuple[int, float, np.ndarray]], evaluator: FrameEvaluator,
        results_csv: str, timing_csv: str, header: Dict[str, str], progress=None,
        embeddings_npz: Optional[str] = None) -> int:
    """Evaluate every frame and write the results and timing CSV files. Returns the number of frames.

    Results get one row per face plus one row (face = -1) per frame without a face. They only depend
    on the input and the models, so the same input gives an identical results file. Timing goes to
    its own file because it changes from run to run. With `embeddings_npz` the face embeddings are saved
    too, so `rematch` can score the run against another set of enrolled faces without the models.
    """
    n = 0
    keys, vectors = [], []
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
                if f.get('embedding') is not None:
                    keys.append((index, k))
                    vectors.append(f['embedding'])
            timing.writerow([index, tm['faces'], f'{tm["detect_ms"]:.2f}', f'{tm["embed_ms"]:.2f}',
                             f'{tm["liveness_ms"]:.2f}'])
            n += 1
            if progress:
                progress(n, index, t)
    if embeddings_npz:
        np.savez(embeddings_npz, keys=np.asarray(keys, dtype=np.int64).reshape(-1, 2),
                 embeddings=np.asarray(vectors, dtype=np.float64).reshape(-1, 128))
    return n


# ---------------------------------------------------------------- reading results back

@dataclass
class Face:
    w: int
    det_score: float
    nearest: str
    match_distance: float
    liveness: float
    x: int = 0
    y: int = 0
    h: int = 0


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
                                         float(row['match_distance']), float(row['liveness']),
                                         int(row['x']), int(row['y']), int(row['h'])))
    return header, frames


def rematch(frames: Sequence[Frame], embeddings_npz: str, database) -> None:
    """Replace the nearest name and distance of every face, using the saved embeddings and `database`."""
    with np.load(embeddings_npz) as data:
        saved = {tuple(key): emb for key, emb in zip(data['keys'].tolist(), data['embeddings'])}
    for fr in frames:
        for k, face in enumerate(fr.faces):
            if (fr.index, k) not in saved:
                raise ValueError(f'{embeddings_npz} has no embedding for frame {fr.index}, face {k}')
            face.nearest, face.match_distance = database.closest(saved[(fr.index, k)]) or (UNKNOWN, -1.0)


# ---------------------------------------------------------------- decisions and summaries

@dataclass
class Settings:
    detector_confidence: float = 0.6
    match_tolerance: float = 0.6
    liveness_threshold: float = 0.5
    min_consecutive: int = 5
    max_gap_s: float = 1.0
    cooldown_s: float = 300.0
    min_streak_s: float = 1.5
    min_mean_liveness: float = 0.6
    min_liveness_face_px: int = 85
    identity_reuse_s: float = 0.0
    max_not_live_share: float = 0.0
    max_not_live_run_s: float = 0.5


def decide(face: Face, s: Settings) -> Tuple[str, bool]:
    """(identity, liveness score above the threshold), before the min_liveness_face_px limit.

    The tables count this raw result at every width, so clips stay comparable and the limit can be
    checked against the data. Use `votes` for what reaches the attendance vote.
    """
    known = face.nearest != UNKNOWN and 0.0 <= face.match_distance <= s.match_tolerance
    return (face.nearest if known else UNKNOWN), face.liveness >= s.liveness_threshold


def kept(frame: Frame, s: Settings) -> List[Face]:
    """Faces the node would report at `s.detector_confidence`."""
    return [f for f in frame.faces if f.det_score >= s.detector_confidence]


def votes(frame: Frame, s: Settings) -> List[Observation]:
    """Each face that the attendance manager would vote on, with a fresh identification."""
    return [Observation(*decide(f, s), f.liveness, True, Box(f.x, f.y, f.w, f.h))
            for f in kept(frame, s) if not is_too_far(f.w, s.min_liveness_face_px)]


@dataclass
class ReuseStats:
    """What reusing names did over the frames given to the voter. The saved embedding is the right answer."""

    faces: int = 0
    reused: int = 0
    wrong_person: int = 0           # another enrolled name than the face's own embedding gives
    unknown_as_known: int = 0       # a name for a face that its own embedding leaves unknown
    longest_wrong_s: float = 0.0    # longest run of frames with one of these two


def reuse_votes(frames: Sequence[Frame], s: Settings) -> Tuple[List[List[Observation]], ReuseStats]:
    """Like `votes` for every frame in order, with names reused as the recognition node does."""
    cache = IdentityCache(s.identity_reuse_s)
    stats = ReuseStats()
    out, wrong_since = [], None
    for fr in frames:
        faces = kept(fr, s)
        boxes = [Box(f.x, f.y, f.w, f.h) for f in faces]
        who = cache.lookup(fr.t, boxes)
        wrong = False
        observations = []
        for i, (f, box) in enumerate(zip(faces, boxes)):
            own, live = decide(f, s)
            fresh = who[i] is None
            if fresh:
                who[i] = Identity(own, f.match_distance, fr.t, box)
            name = who[i].name
            stats.faces += 1
            stats.reused += not fresh
            if name != own:
                stats.unknown_as_known += own == UNKNOWN
                stats.wrong_person += own != UNKNOWN
                wrong = True
            if not is_too_far(f.w, s.min_liveness_face_px):
                observations.append(Observation(name, live, f.liveness, fresh, box))
        cache.store(who)
        wrong_since = (fr.t if wrong_since is None else wrong_since) if wrong else None
        if wrong:
            stats.longest_wrong_s = max(stats.longest_wrong_s, fr.t - wrong_since)
        out.append(observations)
    return out, stats


def bin_label(lo: int, hi: int) -> str:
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
            'bin': bin_label(lo, hi), 'faces': len(faces), 'live': live,
            'too_far': sum(1 for f in faces if is_too_far(f.w, s.min_liveness_face_px)),
            'liveness_median': statistics.median(f.liveness for f in faces),
            'match_median': statistics.median(dists) if dists else None,
            'match_max': max(dists) if dists else None,
            'identities': ids,
        })
    return table


def width_total(frames: Sequence[Frame], s: Settings) -> Dict[str, object]:
    """The same numbers as one width_table row, over every kept face."""
    faces = [f for fr in frames for f in kept(fr, s)]
    dists = [f.match_distance for f in faces if f.match_distance >= 0]
    ids: Dict[str, int] = {}
    for f in faces:
        name = decide(f, s)[0]
        ids[name] = ids.get(name, 0) + 1
    return {'bin': 'all', 'faces': len(faces), 'live': sum(1 for f in faces if decide(f, s)[1]),
            'too_far': sum(1 for f in faces if is_too_far(f.w, s.min_liveness_face_px)),
            'liveness_median': statistics.median(f.liveness for f in faces) if faces else None,
            'match_median': statistics.median(dists) if dists else None,
            'match_max': max(dists) if dists else None, 'identities': ids}


def weak_faces(frames: Sequence[Frame], s: Settings) -> int:
    """Faces found at the evaluation confidence but below detector_confidence (the node drops them)."""
    return sum(1 for fr in frames for f in fr.faces if f.det_score < s.detector_confidence)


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
        dists = [f.match_distance for f in faces if f.match_distance >= 0]
        table.append({
            'start': k * bin_s, 'end': (k + 1) * bin_s, 'frames': len(frs),
            'empty': sum(1 for fr in frs if not kept(fr, s)),
            'faces': len(faces), 'live': sum(1 for f in faces if decide(f, s)[1]),
            'liveness_median': statistics.median(f.liveness for f in faces) if faces else None,
            'width_median': statistics.median(f.w for f in faces) if faces else None,
            'unknown': sum(1 for f in faces if decide(f, s)[0] == UNKNOWN),
            'too_far': sum(1 for f in faces if is_too_far(f.w, s.min_liveness_face_px)),
            'match_max': max(dists) if dists else None,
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

    The delay is measured from the first frame of the live streak that led to the event, so it shows
    how long a person must be in view before being logged. Names are reused if `identity_reuse_s` is set.
    """
    observations = reuse_votes(frames, s)[0] if s.identity_reuse_s > 0 else [votes(fr, s) for fr in frames]
    voter = TemporalVoter(s.min_consecutive, s.max_gap_s, s.cooldown_s, s.min_streak_s, s.min_mean_liveness,
                          s.max_not_live_share, s.max_not_live_run_s)
    events = []
    for fr, seen in zip(frames, observations):
        for name in voter.update(fr.t, seen):
            events.append({'identity': name, 't': fr.t, 'frame': fr.index,
                           'delay_s': fr.t - voter.streak_start(name)})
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


def _row(r: Dict[str, object]) -> str:
    ids = ', '.join(f'{k} {v}' for k, v in sorted(r['identities'].items()))
    mm = '-' if r['match_median'] is None else f'{r["match_median"]:.3f}'
    mx = '-' if r['match_max'] is None else f'{r["match_max"]:.3f}'
    if not r['faces']:
        return f'{r["bin"]:>13} | {0:5d} | {"-":>14} | {"-":>7} | {"-":>15} | {mm:>12} | {mx:>9} |'
    return (f'{r["bin"]:>13} | {r["faces"]:5d} | {r["live"]:4d} ({100.0 * r["live"] / r["faces"]:5.1f} %) '
            f'| {r["too_far"]:7d} | {r["liveness_median"]:15.3f} | {mm:>12} | {mx:>9} | {ids}')


def format_summary(header: Dict[str, str], frames: Sequence[Frame], s: Settings,
                   voter_fps: Union[None, float, Sequence[Optional[float]]] = 3.0,
                   timing: Optional[Dict[str, List[float]]] = None,
                   by_time: Optional[float] = None, from_s: Optional[float] = None,
                   to_s: Optional[float] = None, max_events: int = 10) -> str:
    """Summary text. `frames` should already be cut to [from_s, to_s); the limits are only printed.

    `voter_fps` is one rate or a list of rates; None or 0 means every frame.
    """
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
    weak = weak_faces(frames, s)
    if weak:
        lines.append(f'not counted: {weak} detection(s) with confidence {header.get("eval_confidence", "?")} '
                     f'to {s.detector_confidence} (the node drops them)')
    if s.min_liveness_face_px > 0:
        lines.append(f'too far: faces narrower than {s.min_liveness_face_px} px get no live/spoof verdict and no '
                     f'vote; "judged live" below is the raw score against the threshold at every width')
    lines.append('')
    lines.append('face width px | faces | judged live    | too far | liveness median | match median | match max '
                 '| identities')
    for r in width_table(frames, s):
        lines.append(_row(r))
    lines.append(_row(width_total(frames, s)))
    if by_time:
        lines.append('')
        lines.append('time s        | frames | no face | faces | judged live    | liveness median | width median '
                     '| too far | unknown | match max')
        for r in time_table(frames, s, by_time):
            span = f'{r["start"]:g}-{r["end"]:g}'
            if r['faces']:
                live = f'{r["live"]:4d} ({100.0 * r["live"] / r["faces"]:5.1f} %)'
                med = f'{r["liveness_median"]:15.3f} | {r["width_median"]:12.0f}'
                unk = f'{r["too_far"]:7d} | {r["unknown"]:7d}'
            else:
                live, med, unk = f'{"-":>14}', f'{"-":>15} | {"-":>12}', f'{"-":>7} | {"-":>7}'
            mx = '-' if r['match_max'] is None else f'{r["match_max"]:.3f}'
            lines.append(f'{span:>13} | {r["frames"]:6d} | {r["empty"]:7d} | {r["faces"]:5d} | {live} | {med} '
                         f'| {unk} | {mx:>9}')
    lines.append('')
    lines.append(f'voter: {s.min_consecutive} live frames in a row AND at least {s.min_streak_s:g} s AND mean '
                 f'liveness >= {s.min_mean_liveness:g}; max gap {s.max_gap_s:g} s, cooldown {s.cooldown_s:g} s')
    if s.identity_reuse_s > 0:
        lines.append(f'names reused for up to {s.identity_reuse_s:g} s; a streak starts on a fresh identification')
    rates = list(voter_fps) if isinstance(voter_fps, (list, tuple)) else [voter_fps]
    for fps in rates:
        voter_frames = subsample(frames, fps or None)
        rate = f'{fps:g} fps' if fps else 'every frame'
        events = simulate_voter(voter_frames, s)
        lines.append(f'  at {rate} ({len(voter_frames)} frames): {len(events)} event(s)')
        if s.identity_reuse_s > 0:
            st = reuse_votes(voter_frames, s)[1]
            without = simulate_voter(voter_frames, replace(s, identity_reuse_s=0.0))
            lines.append(f'    names reused for {st.reused} of {st.faces} faces; wrong person {st.wrong_person}, '
                         f'unknown shown as known {st.unknown_as_known}, longest wrong name '
                         f'{st.longest_wrong_s:.2f} s')
            first = f', first at {without[0]["t"]:.2f} s' if without else ''
            lines.append(f'    without reuse: {len(without)} event(s){first}')
        for e in events[:max_events]:
            lines.append(f'    {e["identity"]} at {e["t"]:.2f} s (frame {e["frame"]}), '
                         f'{e["delay_s"]:.2f} s after its live streak began')
        if len(events) > max_events:
            lines.append(f'    ... {len(events) - max_events} more')
    if timing:
        lines.append('')
        lines.append(f'ms per frame      | with a detection: p50 / p95 (n) | no detection: p50 / p95 (n)'
                     f'   (detections at confidence {header.get("eval_confidence", "?")})')
        for stage in ('detect_ms', 'embed_ms', 'liveness_ms'):
            parts = []
            for kind in ('face', 'no_face'):
                v = timing.get(f'{stage}:{kind}', [])
                parts.append(f'{percentile(v, 50):7.1f} / {percentile(v, 95):7.1f} ({len(v)})' if v else '-')
            lines.append(f'{stage:17} | {parts[0]:>31} | {parts[1]:>27}')
    return '\n'.join(lines)
