"""Offline evaluation of a recording: every frame, same models and decisions as the nodes, no ROS spinning.

Run (inside the dev container, after colcon build):

    ros2 run face_attendance eval_clip run /clips/sweep_lossless.mkv /clips/eval/lossless
    ros2 run face_attendance eval_clip run /bags/m0_live_60s /clips/eval/bag
    ros2 run face_attendance eval_clip run /ws/src/repo/face_attendance/test/data /clips/eval/samples

writes <prefix>.csv (one row per face, plus one per frame without a face; identical for identical input),
<prefix>_timing.csv (per-stage ms per frame) and prints a summary. Then try other thresholds without
running the models again:

    ros2 run face_attendance eval_clip summarize /clips/eval/lossless --liveness-threshold 0.4
    ros2 run face_attendance eval_clip summarize /clips/eval/bag --voter-fps 3
"""
import argparse
import os
import subprocess
import sys

from . import evaluation as ev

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
    p.add_argument('--min-consecutive', type=int, default=5)
    p.add_argument('--max-gap', type=float, default=1.0)
    p.add_argument('--cooldown', type=float, default=300.0)
    p.add_argument('--voter-fps', type=float, default=None,
                   help='feed the voter at most this many frames per second (default: every frame)')


def _settings(a):
    return ev.Settings(a.detector_confidence, a.match_tolerance, a.liveness_threshold,
                       a.min_consecutive, a.max_gap, a.cooldown)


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
    timing = ev.read_timing(timing_csv) if os.path.exists(timing_csv) else None
    print(ev.format_summary(header, frames, _settings(a), a.voter_fps, timing))


def cmd_summarize(a):
    results_csv, timing_csv = _paths(a.out_prefix)
    _print_summary(results_csv, timing_csv, a)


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

    a = parser.parse_args(argv)
    if a.command == 'run' and a.eval_confidence > a.detector_confidence:
        parser.error('--eval-confidence must not be above --detector-confidence')
    a.func(a)


if __name__ == '__main__':
    main()
