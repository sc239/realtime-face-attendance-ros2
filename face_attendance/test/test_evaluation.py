"""Offline evaluation: decisions, summaries and voter simulation on synthetic rows, and the full run on
Minivision's sample images (skipped without PyTorch)."""
import os

import cv2
import numpy as np
import pytest

from face_attendance import evaluation as ev
from face_attendance.detector import FaceDetector
from face_attendance.recognizer import UNKNOWN

HERE = os.path.dirname(__file__)
MODELS = os.path.join(HERE, '..', 'models')
DATA = os.path.join(HERE, 'data')


def face(w=150, det=0.9, name='alice', dist=0.3, live=0.9):
    return ev.Face(w, det, name, dist, live)


def frames_at(fps, faces_per_frame):
    return [ev.Frame(i, i / fps, list(fs)) for i, fs in enumerate(faces_per_frame)]


def test_decide_applies_tolerance_and_threshold():
    s = ev.Settings(match_tolerance=0.6, liveness_threshold=0.5)
    assert ev.decide(face(dist=0.6, live=0.5), s) == ('alice', True)    # both limits inclusive, like the nodes
    assert ev.decide(face(dist=0.61, live=0.49), s) == (UNKNOWN, False)
    assert ev.decide(face(name=UNKNOWN, dist=-1.0), s) == (UNKNOWN, True)  # nobody enrolled


def test_detector_confidence_filters_faces_afterwards():
    fr = ev.Frame(0, 0.0, [face(det=0.35), face(det=0.65)])
    assert len(ev.kept(fr, ev.Settings(detector_confidence=0.6))) == 1
    assert len(ev.kept(fr, ev.Settings(detector_confidence=0.3))) == 2


def test_width_table_bins_and_counts():
    frames = frames_at(30, [[face(w=100, live=0.9)], [face(w=100, live=0.2)], [face(w=150, live=0.8)], []])
    table = {r['bin']: r for r in ev.width_table(frames, ev.Settings())}
    assert table['95-105']['faces'] == 2 and table['95-105']['live'] == 1
    assert table['140-175']['faces'] == 1
    assert set(table) == {'95-105', '140-175'}


def test_voter_event_and_delay():
    # 3 empty frames, then alice live in every frame: event on her 5th live frame.
    frames = frames_at(10, [[]] * 3 + [[face()]] * 10)
    events = ev.simulate_voter(frames, ev.Settings(min_consecutive=5, min_streak_s=0.0, min_mean_liveness=0.0))
    assert len(events) == 1
    assert events[0]['frame'] == 7
    assert events[0]['delay_s'] == pytest.approx(0.4)


def test_spoof_frame_restarts_streak_in_simulation():
    seq = [[face()]] * 4 + [[face(live=0.1)]] + [[face()]] * 5
    events = ev.simulate_voter(frames_at(10, seq), ev.Settings(min_consecutive=5, min_streak_s=0.0,
                                                               min_mean_liveness=0.0))
    assert [e['frame'] for e in events] == [9]
    assert events[0]['delay_s'] == pytest.approx(0.4)


def test_default_vote_is_time_based():
    # Live at 30 fps: the old 5-frame vote fired after 0.13 s, the default vote needs 1.5 s.
    events = ev.simulate_voter(frames_at(30, [[face()]] * 90), ev.Settings())
    assert events[0]['delay_s'] == pytest.approx(1.5)
    # A short live burst inside a spoof (0.5 s at 30 fps) never fires, however fast the pipeline is.
    seq = [[face(live=0.1)]] * 10 + [[face(live=0.55)]] * 15 + [[face(live=0.1)]] * 10
    assert ev.simulate_voter(frames_at(30, seq), ev.Settings(cooldown_s=0.0)) == []


def test_mean_distance_cap_in_simulation_and_with_reused_names():
    far = frames_at(30, [[face(dist=0.58)]] * 90)
    assert ev.simulate_voter(far, ev.Settings())                                  # off by default
    assert ev.simulate_voter(far, ev.Settings(max_mean_distance=0.5)) == []
    assert ev.simulate_voter(far, ev.Settings(max_mean_distance=0.5, identity_reuse_s=1.0)) == []
    near = frames_at(30, [[face(dist=0.4)]] * 90)
    assert ev.simulate_voter(near, ev.Settings(max_mean_distance=0.5))


def test_too_far_faces_never_vote():
    far, near = [face(w=84)], [face(w=85)]
    s = ev.Settings(cooldown_s=0.0)
    assert ev.simulate_voter(frames_at(10, [far] * 100), s) == []
    assert ev.simulate_voter(frames_at(10, [near] * 100), s)
    assert ev.simulate_voter(frames_at(10, [far] * 100), ev.Settings(cooldown_s=0.0, min_liveness_face_px=0))


def test_too_far_frame_is_neutral_in_a_streak():
    # A far frame scored as spoof neither breaks the streak nor counts as live.
    s = ev.Settings(min_consecutive=5, min_streak_s=0.0, min_mean_liveness=0.0)
    seq = [[face()]] * 4 + [[face(w=80, live=0.1)]] * 3 + [[face()]]
    assert [e['frame'] for e in ev.simulate_voter(frames_at(10, seq), s)] == [7]
    # Only far frames for longer than max_gap_s: the streak starts again.
    seq = [[face()]] * 4 + [[face(w=80)]] * 12 + [[face()]]
    assert ev.simulate_voter(frames_at(10, seq), s) == []


def test_tables_show_too_far_next_to_the_raw_verdict():
    frames = frames_at(10, [[face(w=60)]] * 10 + [[face(w=100)]] * 10)
    table = {r['bin']: r for r in ev.width_table(frames, ev.Settings())}
    assert (table['55-65']['live'], table['55-65']['too_far']) == (10, 10)
    assert (table['95-105']['live'], table['95-105']['too_far']) == (10, 0)
    assert [r['too_far'] for r in ev.time_table(frames, ev.Settings(), 1.0)] == [10, 0]


def test_summary_total_row_and_time_columns():
    seq = [[face(w=100)]] * 10 + [[face(w=200, name=UNKNOWN, dist=0.7)]] * 10 + [[face(det=0.4)]] * 5
    frames = frames_at(10, seq)
    text = ev.format_summary({'eval_confidence': '0.3'}, frames, ev.Settings(), [3.0, 0], by_time=1.0)
    assert '          all |    20 |' in text
    assert 'not counted: 5 detection(s)' in text
    row = [ln for ln in text.splitlines() if ln.strip().startswith('1-2 |')][0]
    assert row.split('|')[-2].strip() == '10' and row.split('|')[-1].strip() == '0.700'
    assert '  at 3 fps' in text and '  at every frame' in text


def test_subsample_keeps_requested_rate():
    frames = frames_at(30, [[]] * 90)
    kept = ev.subsample(frames, 3.0)
    assert len(kept) == 9
    rounded = [ev.Frame(i, round(i / 30.0, 4), []) for i in range(300)]   # times as the CSV stores them
    assert [len(ev.subsample(rounded, r)) for r in (3, 6, 10, 15)] == [30, 60, 100, 150]
    assert ev.subsample(frames, None) == frames


def test_segment_limits():
    frames = frames_at(10, [[]] * 100)
    assert [fr.index for fr in ev.segment(frames, 2.0, 3.0)] == list(range(20, 30))
    assert len(ev.segment(frames, None, 1.0)) == 10
    assert len(ev.segment(frames, 9.5, None)) == 5


def test_time_table_bins():
    # 10 fps: first 5 s alice live at 100 px, next 5 s empty, then 5 s at 200 px with liveness 0.2.
    frames = frames_at(10, [[face(w=100)]] * 50 + [[]] * 50 + [[face(w=200, live=0.2)]] * 50)
    table = ev.time_table(frames, ev.Settings(), 5.0)
    assert [(r['start'], r['frames'], r['empty'], r['faces'], r['live']) for r in table] == [
        (0.0, 50, 0, 50, 50), (5.0, 50, 50, 0, 0), (10.0, 50, 0, 50, 0)]
    assert table[0]['width_median'] == 100 and table[2]['liveness_median'] == pytest.approx(0.2)
    assert table[1]['liveness_median'] is None


def test_summary_prints_segment_and_time_table():
    frames = ev.segment(frames_at(10, [[face()]] * 100), 2.0, 6.0)
    text = ev.format_summary({}, frames, ev.Settings(), 3.0, by_time=2.0, from_s=2.0, to_s=6.0)
    assert 'segment: 2 s to 6 s only' in text
    assert 'frames: 40,' in text
    assert '2-4 |' in text and '4-6 |' in text
    assert '3 fps' in text


class FakeEvaluator:
    """Two faces on even frames, none on odd frames; no models needed."""

    def evaluate(self, bgr):
        if int(bgr[0, 0, 0]) % 2:
            return [], {'faces': 0, 'detect_ms': 1.0, 'embed_ms': 0.0, 'liveness_ms': 0.0}
        faces = [{'x': 1, 'y': 2, 'w': 120, 'h': 130, 'det_score': 0.95, 'nearest': 'alice',
                  'match_distance': 0.25, 'liveness': 0.97},
                 {'x': 300, 'y': 20, 'w': 90, 'h': 95, 'det_score': 0.4, 'nearest': UNKNOWN,
                  'match_distance': -1.0, 'liveness': 0.3}]
        return faces, {'faces': 2, 'detect_ms': 5.0, 'embed_ms': 200.0, 'liveness_ms': 50.0}


def fake_frames(n):
    for i in range(n):
        yield i, i / 30.0, np.full((4, 4, 3), i, np.uint8)


def test_run_writes_rows_and_reads_back(tmp_path):
    results, timing = str(tmp_path / 'r.csv'), str(tmp_path / 'r_timing.csv')
    assert ev.run(fake_frames(6), FakeEvaluator(), results, timing, {'input': 'fake'}) == 6
    header, frames = ev.read_results(results)
    assert header['input'] == 'fake'
    assert [len(f.faces) for f in frames] == [2, 0, 2, 0, 2, 0]
    assert len(ev.read_timing(timing)['embed_ms:face']) == 3
    assert ev.read_timing(timing, {0, 1})['embed_ms:face'] == [200.0]   # only the chosen frames
    summary = ev.format_summary(header, frames, ev.Settings(), timing=ev.read_timing(timing))
    assert 'with no face: 3 of 6' in summary


def test_results_file_is_identical_for_identical_input(tmp_path):
    paths = []
    for k in range(2):
        r = str(tmp_path / f'r{k}.csv')
        ev.run(fake_frames(5), FakeEvaluator(), r, str(tmp_path / f't{k}.csv'), {'input': 'fake'})
        paths.append(r)
    assert open(paths[0]).read() == open(paths[1]).read()


def test_image_msg_conversion_matches_bgr():
    class Msg:
        pass
    rgb = np.arange(2 * 3 * 3, dtype=np.uint8).reshape(2, 3, 3)
    m = Msg()
    m.encoding, m.height, m.width, m.step, m.data = 'rgb8', 2, 3, 9, rgb.tobytes()
    assert np.array_equal(ev.image_msg_to_bgr(m), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))


def test_sample_images_end_to_end(tmp_path):
    pytest.importorskip('torch')
    from face_attendance.liveness import LivenessClassifier
    detector = FaceDetector(os.path.join(MODELS, 'detection', 'deploy.prototxt'),
                            os.path.join(MODELS, 'detection', 'Widerface-RetinaFace.caffemodel'), 0.3)
    evaluator = ev.FrameEvaluator(detector, None, None, LivenessClassifier(os.path.join(MODELS, 'anti_spoof')))
    files = [os.path.join(DATA, n) for n in ('image_F1.jpg', 'image_F2.jpg', 'image_T1.jpg')]
    frames = ((i, float(i), cv2.imread(f)) for i, f in enumerate(files))
    results = str(tmp_path / 'samples.csv')
    ev.run(frames, evaluator, results, str(tmp_path / 't.csv'), {})
    _, rows = ev.read_results(results)
    s = ev.Settings()
    verdicts = [[ev.decide(f, s)[1] for f in ev.kept(fr, s)] for fr in rows]
    assert verdicts == [[False], [False], [True]]
