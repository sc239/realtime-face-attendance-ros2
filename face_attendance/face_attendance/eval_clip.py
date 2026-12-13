"""Offline evaluation of a recording: every frame, same models and decisions as the nodes, no ROS spinning.

Run (inside the dev container, after colcon build):

    ros2 run face_attendance eval_clip run /clips/sweep_lossless.mkv /clips/eval/lossless
    ros2 run face_attendance eval_clip run /bags/m0_live_60s /clips/eval/bag
    ros2 run face_attendance eval_clip run /ws/src/repo/face_attendance/test/data /clips/eval/samples

writes <prefix>.csv (one row per face, plus one per frame without a face; identical for identical input),
<prefix>_timing.csv (per-stage ms per frame) and prints a summary. Then try other thresholds without
running the models again:

    ros2 run face_attendance eval_clip summarize /clips/eval/lossless --liveness-threshold 0.4
    ros2 run face_attendance eval_clip summarize /clips/eval/bag --by-time 5
    ros2 run face_attendance eval_clip summarize /clips/eval/spoof --from-s 10 --to-s 50 --cooldown 0 \\
        --voter-fps 3,6,10,15,0

Brightness, contrast, colour and motion of the faces (second pass over the recording, no models):

    ros2 run face_attendance eval_clip image-stats /clips/eval/lossless
    ros2 run face_attendance eval_clip conditions /clips/eval/lossless /clips/eval/spoof:10-50
"""
import argparse
import os
import subprocess
import sys

from . import evaluation as ev
from . import image_stats

DEFAULT_FACE_DB = '~/.ros/face_attendance/faces'


def _share_dir():
    try:
        from ament_index_python.packages import get_package_share_directory
        return get_package_share_directory('face_attendance')
    except Exception:  # running from a source tree without ROS
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def _commit():
    src = os.path.dirname(os.path.realpath(__file__))
    try:
        sha = subprocess.run(['git', '-c', 'safe.directory=*', '-C', src, 'rev-parse', '--short', 'HEAD'],
                             capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(['git', '-c', 'safe.directory=*', '-C', src, 'status', '--porcelain',
                                '--untracked-files=no'], capture_output=True, text=True).stdout.strip()
        return sha + (' (with uncommitted changes)' if dirty else '')
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'


def _add_settings_args(p):
    p.add_argument('--detector-confidence', type=float, default=0.6)
    p.add_argument('--match-tolerance', type=float, default=0.6)
    p.add_argument('--liveness-threshold', type=float, default=0.5)
    p.add_argument('--min-liveness-face-px', type=int, default=85,
                   help='faces narrower than this are "too far": no verdict, no vote (0: off)')
    p.add_argument('--min-consecutive', type=int, default=5)
    p.add_argument('--max-gap', type=float, default=1.0)
    p.add_argument('--cooldown', type=float, default=300.0, help='voter cooldown in s (0: every streak can fire)')
    p.add_argument('--min-streak', type=float, default=1.5,
                   help='voter: the live streak must last at least this many seconds (0: frame count only)')
    p.add_argument('--min-mean-liveness', type=float, default=0.6,
                   help='voter: mean liveness over the streak must reach this (0: off)')
    p.add_argument('--voter-fps', type=_rates, default=[3.0],
                   help='feed the voter at most this many frames per second, like the live pipeline with a face '
                        'in view; a comma list prints one line per rate, e.g. 3,6,10,15,0 (default 3; 0 = every '
                        'frame)')
    p.add_argument('--by-time', type=float, default=None, metavar='S',
                   help='also print a table per S-second bin of the clip time')
    p.add_argument('--from-s', type=float, default=None, help='judge only frames from this clip time on (s)')
    p.add_argument('--to-s', type=float, default=None, help='judge only frames before this clip time (s)')


def _rates(text):
    try:
        rates = [float(x) for x in text.split(',') if x.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError(f'not a number list: {text}')
    if not rates or any(r < 0 for r in rates):
        raise argparse.ArgumentTypeError('rates must be 0 or above')
    return rates


def _settings(a):
    return ev.Settings(a.detector_confidence, a.match_tolerance, a.liveness_threshold,
                       a.min_consecutive, a.max_gap, a.cooldown, a.min_streak, a.min_mean_liveness,
                       a.min_liveness_face_px)


def _paths(prefix):
    prefix = prefix[:-4] if prefix.endswith('.csv') else prefix
    return prefix + '.csv', prefix + '_timing.csv'


def cmd_run(a):
    import torch
    from .detector import FaceDetector
    from .liveness import LivenessClassifier
    from .recognizer import FaceDatabase, FaceEncoder

    share = _share_dir()
    detector = FaceDetector(os.path.join(share, 'models/detection/deploy.prototxt'),
                            os.path.join(share, 'models/detection/Widerface-RetinaFace.caffemodel'),
                            a.eval_confidence, a.min_face_size)
    classifier = LivenessClassifier(os.path.join(share, 'models/anti_spoof'), 'cpu')
    encoder, database = None, None
    if not a.no_recognition:
        encoder = FaceEncoder()
        database = FaceDatabase(a.face_db_dir)

    results_csv, timing_csv = _paths(a.out_prefix)
    os.makedirs(os.path.dirname(os.path.abspath(results_csv)), exist_ok=True)
    header = {
        'input': os.path.abspath(a.input) + (f' (topic {a.topic})' if os.path.isdir(a.input) else ''),
        'every': str(a.every),
        'commit': _commit(),
        'eval_confidence': str(a.eval_confidence),
        'min_face_size': str(a.min_face_size),
        'enrolled': ('recognition off' if a.no_recognition
                     else f'{", ".join(database.names) or "nobody"} ({database.directory})'),
        'torch_threads': str(torch.get_num_threads()),
    }

    def progress(n, index, t):
        if n % 100 == 0:
            print(f'  {n} frames (input frame {index}, {t:.1f} s)', file=sys.stderr, flush=True)

    print(f'Evaluating {a.input} ...', file=sys.stderr)
    n = ev.run(ev.iter_frames(a.input, a.topic, a.every), ev.FrameEvaluator(detector, encoder, database, classifier),
               results_csv, timing_csv, header, progress)
    print(f'{n} frames -> {results_csv}, {timing_csv}\n', file=sys.stderr)
    _print_summary(results_csv, timing_csv, a)


def _print_summary(results_csv, timing_csv, a):
    header, frames = ev.read_results(results_csv)
    frames = ev.segment(frames, a.from_s, a.to_s)
    timing = (ev.read_timing(timing_csv, {fr.index for fr in frames})
              if os.path.exists(timing_csv) else None)
    print(ev.format_summary(header, frames, _settings(a), a.voter_fps, timing,
                            a.by_time, a.from_s, a.to_s))


def cmd_summarize(a):
    results_csv, timing_csv = _paths(a.out_prefix)
    _print_summary(results_csv, timing_csv, a)


def _clip_range(text):
    """'prefix' or 'prefix:from-to' (seconds, either side may be empty) to (prefix, from_s, to_s)."""
    prefix, sep, span = text.rpartition(':')
    if not sep:
        return text, None, None
    lo, dash, hi = span.partition('-')
    try:
        if not dash:
            raise ValueError
        return prefix, float(lo) if lo else None, float(hi) if hi else None
    except ValueError:
        raise argparse.ArgumentTypeError(f'expected prefix or prefix:from-to in seconds, got {text}')


def cmd_image_stats(a):
    for prefix in a.out_prefix:
        results_csv, _ = _paths(prefix)
        header, frames = ev.read_results(results_csv)
        source, _, topic = header['input'].partition(' (topic ')
        path = results_csv[:-4] + '_image.csv'
        rows = image_stats.write_stats(
            ev.iter_frames(a.input or source, topic.rstrip(')') or '/camera/image_raw'), frames, path)
        print(f'{rows} rows -> {path}', file=sys.stderr)


def cmd_conditions(a):
    s = ev.Settings(detector_confidence=a.detector_confidence, liveness_threshold=a.liveness_threshold)
    clips = []
    for prefix, from_s, to_s in a.clips:
        results_csv, _ = _paths(prefix)
        _, frames = ev.read_results(results_csv)
        samples = image_stats.read_samples(ev.segment(frames, from_s, to_s), results_csv[:-4] + '_image.csv', s)
        if a.min_width or a.max_width:
            samples = [x for x in samples if a.min_width <= x.width < (a.max_width or 10000)]
        span = '' if from_s is None and to_s is None else f' {from_s or 0:g}-{"end" if to_s is None else f"{to_s:g}"} s'
        clips.append((os.path.basename(results_csv)[:-4] + span, samples))
    print(image_stats.format_conditions(clips, s, pooled=not a.no_pooled))


def main(argv=None):
    parser = argparse.ArgumentParser(prog='eval_clip', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('run', help='evaluate a video, image, image folder or bag')
    p.add_argument('input', help='video file, image file, folder of images, or rosbag2 folder')
    p.add_argument('out_prefix', help='writes <out_prefix>.csv and <out_prefix>_timing.csv')
    p.add_argument('--topic', default='/camera/image_raw', help='image topic when the input is a bag')
    p.add_argument('--every', type=int, default=1, help='evaluate every Nth frame only (quick look)')
    p.add_argument('--face-db-dir', default=DEFAULT_FACE_DB)
    p.add_argument('--no-recognition', action='store_true', help='skip dlib embeddings (faster)')
    p.add_argument('--eval-confidence', type=float, default=0.3,
                   help='detector confidence used while evaluating; higher thresholds are applied afterwards')
    p.add_argument('--min-face-size', type=int, default=40)
    _add_settings_args(p)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser('summarize', help='summary of an earlier run, with any thresholds')
    p.add_argument('out_prefix')
    _add_settings_args(p)
    p.set_defaults(func=cmd_summarize)

    p = sub.add_parser('image-stats', help='brightness, contrast and colour of the faces of earlier runs')
    p.add_argument('out_prefix', nargs='+', help='writes <out_prefix>_image.csv')
    p.add_argument('--input', help='the recording, if it was renamed or moved since the run (one prefix only)')
    p.set_defaults(func=cmd_image_stats)

    p = sub.add_parser('conditions', help='compare the image conditions of clips (needs image-stats first)')
    p.add_argument('clips', nargs='+', type=_clip_range, metavar='prefix[:from-to]',
                   help='earlier runs, each with an optional time range in s')
    p.add_argument('--detector-confidence', type=float, default=0.6)
    p.add_argument('--liveness-threshold', type=float, default=0.5)
    p.add_argument('--min-width', type=int, default=0, help='only faces at least this wide (px)')
    p.add_argument('--max-width', type=int, default=0, help='only faces narrower than this (px, 0: no limit)')
    p.add_argument('--no-pooled', action='store_true', help='only the table per clip')
    p.set_defaults(func=cmd_conditions)

    a = parser.parse_args(argv)
    if a.command == 'run' and a.eval_confidence > a.detector_confidence:
        parser.error('--eval-confidence must not be above --detector-confidence')
    if a.command == 'image-stats' and a.input and len(a.out_prefix) > 1:
        parser.error('--input needs exactly one prefix')
    if a.command not in ('run', 'summarize'):
        return a.func(a)
    if a.by_time is not None and a.by_time <= 0:
        parser.error('--by-time must be above 0')
    if a.from_s is not None and a.to_s is not None and a.to_s <= a.from_s:
        parser.error('--to-s must be above --from-s')
    a.func(a)


if __name__ == '__main__':
    main()
