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

Score the same run with other people enrolled (the real face folder is only read, never written):

    ros2 run face_attendance eval_clip enroll /clips/enroll_P1.png P1 /clips/faces_P0_P1
    ros2 run face_attendance eval_clip summarize /clips/eval/two_faces --face-db-dir /clips/faces_P0_P1

What each liveness model says on its own, with a picture of its inputs (no embeddings, about a minute):

    ros2 run face_attendance eval_clip liveness /clips/sweep_tilt.mkv /clips/eval/tilt

Compare liveness settings over all labelled clips (no models, needs the runs and `liveness` results):

    ros2 run face_attendance eval_clip sweep docs/benchmarks/liveness_labels.csv /clips/eval \\
        --liveness-threshold 0.5,0.7 --min-mean-liveness 0.6,0.8 --fusion mean,min

Recompute only the liveness of a stored run with an experimental variant (E16 to E18, D18; `base` must
reproduce the stored liveness):

    ros2 run face_attendance eval_clip rescore /clips/sweep_dim.mkv /clips/eval/dim --variant base,gamma_dark \\
        --out-dir /clips/eval/variants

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
from . import liveness_models
from . import liveness_sweep
from .detector import INPUT_MODES

DEFAULT_FACE_DB = '~/.ros/face_attendance/faces'


def _share_dir():
    try:
        from ament_index_python.packages import get_package_share_directory
        return get_package_share_directory('face_attendance')
    except Exception:  # running from a source tree without ROS
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def _variant_names():
    from .liveness_variants import names
    return names()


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
    p.add_argument('--max-mean-distance', type=float, default=0.0,
                   help='voter: mean match distance over the streak must be at most this (0: off; E42, D64)')
    p.add_argument('--identity-reuse', type=float, default=0.0, metavar='S',
                   help='simulate reusing the name of a face that stays in place for up to S seconds (0: off)')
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
                       a.min_liveness_face_px, a.identity_reuse, a.max_mean_distance)


def _paths(prefix):
    prefix = prefix[:-4] if prefix.endswith('.csv') else prefix
    return prefix + '.csv', prefix + '_timing.csv'


def _embeddings_path(results_csv):
    return results_csv[:-4] + '_embeddings.npz'


def _open_faces(directory):
    """The enrolled faces of an existing folder (FaceDatabase alone would create a mistyped one)."""
    from .recognizer import FaceDatabase
    if not os.path.isdir(os.path.expanduser(directory)):
        sys.exit(f'eval_clip: no face folder {directory}')
    return FaceDatabase(directory)


def _enrolled(database):
    return f'{", ".join(database.names) or "nobody"} ({database.directory})'


def _detector(confidence, min_face_size, input_mode='small', retry_confidence=None):
    from .detector import FaceDetector
    share = _share_dir()
    return FaceDetector(os.path.join(share, 'models/detection/deploy.prototxt'),
                        os.path.join(share, 'models/detection/Widerface-RetinaFace.caffemodel'),
                        confidence, min_face_size, input_mode, retry_confidence)


def cmd_run(a):
    import torch
    from .liveness import LivenessClassifier
    from .recognizer import FaceDatabase, FaceEncoder

    encoder, database = None, None
    if not a.no_recognition:
        database = _open_faces(a.face_db_dir) if a.face_db_dir else FaceDatabase(DEFAULT_FACE_DB)
        if not len(database):
            print(f'warning: nobody is enrolled in {database.directory}, every face will be "unknown"',
                  file=sys.stderr)
        encoder = FaceEncoder()
    # the retry of small_then_full follows the node's threshold, not the lower one used while evaluating
    detector = _detector(a.eval_confidence, a.min_face_size, a.detector_input, a.detector_confidence)
    classifier = LivenessClassifier(os.path.join(_share_dir(), 'models/anti_spoof'), 'cpu')

    results_csv, timing_csv = _paths(a.out_prefix)
    os.makedirs(os.path.dirname(os.path.abspath(results_csv)), exist_ok=True)
    header = {
        'input': os.path.abspath(a.input) + (f' (topic {a.topic})' if os.path.isdir(a.input) else ''),
        'every': str(a.every),
        'commit': _commit(),
        'eval_confidence': str(a.eval_confidence),
        'min_face_size': str(a.min_face_size),
        'detector_input': a.detector_input,
        'enrolled': ('recognition off' if a.no_recognition
                     else _enrolled(database)),
        'torch_threads': str(torch.get_num_threads()),
    }

    def progress(n, index, t):
        if n % 100 == 0:
            print(f'  {n} frames (input frame {index}, {t:.1f} s)', file=sys.stderr, flush=True)

    print(f'Evaluating {a.input} ...', file=sys.stderr)
    n = ev.run(ev.iter_frames(a.input, a.topic, a.every), ev.FrameEvaluator(detector, encoder, database, classifier),
               results_csv, timing_csv, header, progress,
               None if a.no_recognition else _embeddings_path(results_csv))
    print(f'{n} frames -> {results_csv}, {timing_csv}\n', file=sys.stderr)
    _print_summary(results_csv, timing_csv, a)


def _print_summary(results_csv, timing_csv, a):
    header, frames = ev.read_results(results_csv)
    if a.command == 'summarize' and a.face_db_dir:
        npz = _embeddings_path(results_csv)
        if not os.path.exists(npz):
            sys.exit(f'eval_clip: no {npz}: this run was made before embeddings were saved (or without '
                     'recognition). Run the clip again to score it against other faces.')
        database = _open_faces(a.face_db_dir)
        ev.rematch(frames, npz, database)
        header['enrolled'] = _enrolled(database)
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


def cmd_liveness(a):
    import cv2
    from .liveness import LivenessClassifier

    s = ev.Settings(detector_confidence=a.detector_confidence, liveness_threshold=a.liveness_threshold)
    results_csv, _ = _paths(a.out_prefix)
    base = results_csv[:-4] + '_models'
    os.makedirs(os.path.dirname(os.path.abspath(base)), exist_ok=True)
    classifier = LivenessClassifier(os.path.join(_share_dir(), 'models/anti_spoof'), 'cpu')
    header = {'input': os.path.abspath(a.input), 'commit': _commit(), 'eval_confidence': '0.3',
              'detector_input': a.detector_input}
    n = liveness_models.run(ev.iter_frames(a.input, a.topic),
                            _detector(0.3, 40, a.detector_input, a.detector_confidence),
                            classifier, base + '.csv', header)
    print(f'{n} frames -> {base}.csv', file=sys.stderr)
    names, rows = liveness_models.read(base + '.csv')
    print(liveness_models.format_models(os.path.basename(a.input), names, rows, s))
    if a.crops:
        sheet = liveness_models.contact_sheet(ev.iter_frames(a.input, a.topic), liveness_models.pick(rows, a.crops, s),
                                              names, classifier.crops, s)
        if sheet is not None:
            cv2.imwrite(base + '_crops.png', sheet)
            print(f'model inputs -> {base}_crops.png (shows faces, keep it private)', file=sys.stderr)


def cmd_rescore(a):
    from . import liveness_variants as lv
    from .liveness import LivenessClassifier

    try:
        variants = [lv.parse(n) for n in a.variant.split(',')]
    except ValueError as e:
        sys.exit(f'eval_clip: {e}')
    results_csv, _ = _paths(a.run_prefix)
    stem = os.path.join(a.out_dir or os.path.dirname(os.path.abspath(results_csv)),
                        os.path.basename(results_csv)[:-4])
    todo = [v for v in variants if not os.path.exists(f'{stem}__{v.name}.csv')]
    for v in variants:
        if v not in todo:
            print(f'{stem}__{v.name}.csv exists, skipped', file=sys.stderr)
    if not todo:
        return
    os.makedirs(os.path.dirname(stem), exist_ok=True)
    header, rows = lv.read_rows(results_csv)
    scorer = lv.VariantScorer(LivenessClassifier(os.path.join(_share_dir(), 'models/anti_spoof'), 'cpu'))
    out = lv.rescore(ev.iter_frames(a.input, a.topic), rows, scorer, todo, a.face_stride)
    model_fields = ['frame', 't_s', 'face', 'x', 'y', 'w', 'h', 'det_score', 'liveness']
    for name in scorer.classifier.names:
        model_fields += [f'{name}:{c}' for c in ('print', 'real', 'replay', 'grey')]
    for v in todo:
        res, mod, secs, count = out[v.name]
        ms = 1000 * secs / count if count else 0.0
        head = dict(header, rescore_of=os.path.abspath(results_csv), rescore_commit=_commit(),
                    liveness_variant=v.name, face_stride=a.face_stride, liveness_ms_per_face=f'{ms:.2f}')
        lv.write_csv(f'{stem}__{v.name}_models.csv', head, model_fields, mod)
        lv.write_csv(f'{stem}__{v.name}.csv', head, ev.RESULT_FIELDS, res)
        line = f'{v.name}: {count} faces, {ms:.1f} ms per face in the models'
        if v.name == 'base':
            stored = {(r['frame'], r['face']): float(r['liveness']) for r in rows if int(r['face']) >= 0}
            diff = max((abs(float(r['liveness']) - stored[(r['frame'], r['face'])]) for r in mod), default=0.0)
            line += f'; largest difference against the stored liveness {diff:.6f}'
        print(f'{line} -> {stem}__{v.name}.csv')


def cmd_enroll(a):
    import cv2
    from . import face_sets
    from .recognizer import FaceEncoder

    bgr = cv2.imread(a.image)
    if bgr is None:
        sys.exit(f'eval_clip: cannot read {a.image}')
    copy_from = None if a.empty else (a.copy_from or DEFAULT_FACE_DB)
    try:
        database = face_sets.prepare(a.face_set, DEFAULT_FACE_DB, copy_from)
        closest = face_sets.enroll_image(database, a.name, bgr, _detector(0.6, 40), FaceEncoder(), a.add_sample)
    except ValueError as e:
        sys.exit(f'eval_clip: {e}')
    print(f'Enrolled "{a.name.strip()}" ({database.samples(a.name.strip())} sample(s)). '
          f'Face set: {_enrolled(database)}')
    if closest:
        print(f'Nearest face before this one: {closest[0]}, distance {closest[1]:.3f} (same person if 0.6 or less)')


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


def cmd_sweep(a):
    labels = liveness_sweep.read_labels(a.labels)
    settings = [liveness_sweep.Setting(t, m, f) for f in a.fusion.split(',') for t in a.liveness_threshold
                for m in a.min_mean_liveness]
    s = ev.Settings(detector_confidence=a.detector_confidence, min_liveness_face_px=a.min_liveness_face_px)
    try:
        clips = liveness_sweep.load(a.eval_dir, labels, sorted({x.fusion for x in settings}))
    except (OSError, ValueError) as e:
        sys.exit(f'eval_clip: {e}')
    results = liveness_sweep.sweep(clips, labels, settings, s, a.voter_fps)
    print(f'commit: {_commit()}   detector_confidence {s.detector_confidence}, no vote below '
          f'{s.min_liveness_face_px} px')
    print(liveness_sweep.format_sweep(settings, results, a.voter_fps, a.known_bad.split(','), not a.verdict_only))


def main(argv=None):
    parser = argparse.ArgumentParser(prog='eval_clip', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)

    p = sub.add_parser('run', help='evaluate a video, image, image folder or bag')
    p.add_argument('input', help='video file, image file, folder of images, or rosbag2 folder')
    p.add_argument('out_prefix', help='writes <out_prefix>.csv and <out_prefix>_timing.csv')
    p.add_argument('--topic', default='/camera/image_raw', help='image topic when the input is a bag')
    p.add_argument('--every', type=int, default=1, help='evaluate every Nth frame only (quick look)')
    p.add_argument('--face-db-dir', default=None,
                   help=f'folder with the enrolled faces (default {DEFAULT_FACE_DB}); see also `enroll`')
    p.add_argument('--no-recognition', action='store_true', help='skip dlib embeddings (faster)')
    p.add_argument('--eval-confidence', type=float, default=0.3,
                   help='detector confidence used while evaluating; higher thresholds are applied afterwards')
    p.add_argument('--min-face-size', type=int, default=40)
    p.add_argument('--detector-input', choices=INPUT_MODES, default='small',
                   help='detector input size, as the node parameter detector_input (default small)')
    _add_settings_args(p)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser('summarize', help='summary of an earlier run, with any thresholds')
    p.add_argument('out_prefix')
    p.add_argument('--face-db-dir', default=None,
                   help='score the run against the faces enrolled in this folder instead of those of the run')
    _add_settings_args(p)
    p.set_defaults(func=cmd_summarize)

    p = sub.add_parser('liveness', help='score of each liveness model on its own, without recognition')
    p.add_argument('input', help='video file, image file, folder of images, or rosbag2 folder')
    p.add_argument('out_prefix', help='writes <out_prefix>_models.csv and <out_prefix>_models_crops.png')
    p.add_argument('--topic', default='/camera/image_raw', help='image topic when the input is a bag')
    p.add_argument('--crops', type=int, default=20, help='number of model inputs to draw (0: none)')
    p.add_argument('--detector-confidence', type=float, default=0.6)
    p.add_argument('--liveness-threshold', type=float, default=0.5)
    p.add_argument('--detector-input', choices=INPUT_MODES, default='small',
                   help='detector input size, as the node parameter detector_input (default small)')
    p.set_defaults(func=cmd_liveness)

    p = sub.add_parser('sweep', help='compare liveness settings over many labelled clips, without the models')
    p.add_argument('labels', help='CSV with run, kind (real or fake), from_s, to_s')
    p.add_argument('eval_dir', help='folder with <run>.csv and, for --fusion other than mean, <run>_models.csv')
    p.add_argument('--liveness-threshold', type=_rates, default=[0.5],
                   help='comma list; the first one is the reference')
    p.add_argument('--min-mean-liveness', type=_rates, default=[0.6], help='comma list for the mean of the vote')
    p.add_argument('--fusion', default='mean', help='comma list: mean, min, w4=0.7 (weight of the 4x model)')
    p.add_argument('--voter-fps', type=_rates, default=[3.0, 6.0, 10.0, 15.0, 0.0])
    p.add_argument('--detector-confidence', type=float, default=0.6)
    p.add_argument('--min-liveness-face-px', type=int, default=85)
    p.add_argument('--known-bad', default='tilt', help='real clips that only must not get worse (comma list)')
    p.add_argument('--verdict-only', action='store_true', help='only PASS or FAIL per setting, without the tables')
    p.set_defaults(func=cmd_sweep)

    p = sub.add_parser('rescore', help='recompute only the liveness of a stored run with an experimental variant')
    p.add_argument('input', help='the recording of the run')
    p.add_argument('run_prefix',
                   help='the stored run; writes <prefix>__<variant>.csv and <prefix>__<variant>_models.csv')
    p.add_argument('--variant', default='base', help='comma list: ' + ', '.join(_variant_names()))
    p.add_argument('--out-dir', default=None, help='folder for the new files (default: next to the run)')
    p.add_argument('--face-stride', type=int, default=1, help='score every Nth face only (tables, not the vote)')
    p.add_argument('--topic', default='/camera/image_raw', help='image topic when the input is a bag')
    p.set_defaults(func=cmd_rescore)

    p = sub.add_parser('enroll', help='add a person from a still image to a throwaway set of enrolled faces')
    p.add_argument('image', help='image with exactly one face')
    p.add_argument('name')
    p.add_argument('face_set', help='folder of the set; a new one starts with copies of the real enrolled faces')
    p.add_argument('--copy-from', default=None, help=f'where a new set copies faces from (default {DEFAULT_FACE_DB})')
    p.add_argument('--empty', action='store_true', help='start a new set with nobody in it')
    p.add_argument('--add-sample', action='store_true',
                   help='the person is already in the set: keep the old picture and add this one')
    p.set_defaults(func=cmd_enroll)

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
