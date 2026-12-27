from face_attendance.attendance import AttendanceLog, TemporalVoter
from face_attendance.recognizer import UNKNOWN


def feed(voter, frames, fps=30.0, t0=1000.0):
    logged = []
    for i, obs in enumerate(frames):
        logged += [(i, n) for n in voter.update(t0 + i / fps, obs)]
    return logged


def test_logs_after_consecutive_live_frames():
    v = TemporalVoter(min_consecutive=5, max_gap_s=1.0, cooldown_s=300)
    assert feed(v, [[('alice', True)]] * 5) == [(4, 'alice')]


def test_spoof_frame_breaks_streak():
    v = TemporalVoter(min_consecutive=3)
    frames = [[('alice', True)], [('alice', True)], [('alice', False)], [('alice', True)], [('alice', True)]]
    assert feed(v, frames) == []


def test_unknown_and_spoofed_never_logged():
    v = TemporalVoter(min_consecutive=1)
    assert feed(v, [[(UNKNOWN, True), ('bob', False)]] * 10) == []


def test_cooldown_prevents_double_logging():
    v = TemporalVoter(min_consecutive=2, cooldown_s=60)
    assert feed(v, [[('alice', True)]] * 30) == [(1, 'alice')]
    # After the cooldown the same person can be logged again.
    assert v.update(1000.0 + 61, [('alice', True)]) == []
    assert v.update(1000.0 + 61.1, [('alice', True)]) == ['alice']


def test_gap_restarts_count():
    v = TemporalVoter(min_consecutive=2, max_gap_s=0.5)
    assert v.update(0.0, [('alice', True)]) == []
    assert v.update(2.0, [('alice', True)]) == []   # gap too long: count restarts at 1
    assert v.update(2.1, [('alice', True)]) == ['alice']


def test_duplicate_boxes_count_once_per_frame():
    v = TemporalVoter(min_consecutive=2)
    assert v.update(0.0, [('alice', True), ('alice', True)]) == []


def test_two_people_tracked_independently():
    v = TemporalVoter(min_consecutive=2)
    v.update(0.0, [('alice', True), ('bob', True)])
    assert sorted(v.update(0.03, [('alice', True), ('bob', True)])) == ['alice', 'bob']


def test_missing_frame_is_neutral_but_spoof_frame_breaks():
    v = TemporalVoter(min_consecutive=3, max_gap_s=1.0)
    frames = [[('alice', True)], [], [('alice', True)], [(UNKNOWN, True)], [('alice', True)]]
    assert feed(v, frames) == [(4, 'alice')]          # no detection / unknown: streak goes on
    v = TemporalVoter(min_consecutive=3, max_gap_s=1.0)
    frames = [[('alice', True)], [('alice', True)], [('alice', True), ('alice', False)], [('alice', True)]]
    assert feed(v, frames) == []   # a spoofed box of alice breaks it, even next to a live one


def test_long_gap_restarts_even_without_spoof():
    v = TemporalVoter(min_consecutive=2, max_gap_s=0.5)
    assert v.update(0.0, [('alice', True)]) == []
    assert v.update(0.3, []) == []
    assert v.update(0.9, [('alice', True)]) == []      # 0.9 s since the last live sighting
    assert v.update(1.0, [('alice', True)]) == ['alice']
    assert v.streak_start('alice') == 0.9


def test_streak_must_last_min_streak_s_at_any_frame_rate():
    for fps in (3.0, 10.0, 30.0):
        v = TemporalVoter(min_consecutive=5, min_streak_s=1.5)
        logged = feed(v, [[('alice', True, 0.9)]] * 100, fps=fps)
        first = logged[0][0]
        assert first / fps >= 1.5 - 1e-9 and (first - 1) / fps < 1.5
        assert first >= 4                                # and never fewer than 5 frames


def test_mean_liveness_over_the_streak():
    frames = [[('alice', True, 0.55)]] * 60
    assert feed(TemporalVoter(min_consecutive=5, min_streak_s=1.0, min_mean_liveness=0.6), frames) == []
    assert feed(TemporalVoter(min_consecutive=5, min_streak_s=1.0, min_mean_liveness=0.5), frames)[0] == (30, 'alice')


def tolerant(**k):
    return TemporalVoter(min_consecutive=5, min_streak_s=1.5, min_mean_liveness=0.6,
                         max_not_live_share=k.get('x', 0.2), max_not_live_run_s=k.get('g', 0.5))


def test_tolerant_streak_is_off_by_default():
    assert TemporalVoter().max_not_live_share == 0.0
    # One not-live frame in a long live run at 30 fps: the default restarts the streak there.
    frames = [[('alice', True, 0.9)]] * 30 + [[('alice', False, 0.4)]] + [[('alice', True, 0.9)]] * 60
    assert feed(TemporalVoter(min_consecutive=5, min_streak_s=1.5, min_mean_liveness=0.6), frames)[0] == (76, 'alice')


def test_tolerant_streak_survives_a_single_not_live_frame():
    frames = [[('alice', True, 0.9)]] * 30 + [[('alice', False, 0.4)]] + [[('alice', True, 0.9)]] * 60
    assert feed(tolerant(), frames)[0] == (45, 'alice')    # 1.5 s from the first frame, as with no gap


def test_tolerant_streak_breaks_when_the_share_is_too_high():
    # 1 frame in 3 not live: share 0.33 over the last 1.5 s, above 0.2.
    frames = [[('alice', i % 3 != 2, 0.9 if i % 3 != 2 else 0.3)] for i in range(120)]
    assert feed(tolerant(x=0.2), frames) == []
    assert feed(tolerant(x=0.34), frames)[0][1] == 'alice'


def test_tolerant_streak_breaks_on_a_long_not_live_run():
    frames = [[('alice', True, 0.95)]] * 10 + [[('alice', False, 0.4)]] * 20 + [[('alice', True, 0.95)]] * 60
    # 20 not-live frames at 30 fps last 0.63 s: longer than 0.5 s.
    v = tolerant(x=0.9, g=0.5)
    assert feed(v, frames)[0] == (75, 'alice')             # restarted at frame 30, logged 1.5 s later
    assert feed(tolerant(x=0.9, g=0.0), frames)[0] == (45, 'alice')   # no run limit


def test_tolerant_streak_counts_not_live_scores_in_the_mean_and_cannot_start_or_fire():
    # A replay-like pattern: live frames just over 0.5, not-live frames far under: the mean stays below 0.6.
    frames = [[('alice', i % 4 != 3, 0.62 if i % 4 != 3 else 0.2)] for i in range(150)]
    assert feed(tolerant(x=0.3), frames) == []
    v = tolerant()
    assert feed(v, [[('alice', False, 0.4)]] * 60) == []
    assert v.streak_start('alice') is None


def test_log_roundtrip(tmp_path):
    import datetime as dt
    log = AttendanceLog(str(tmp_path / 'sub' / 'att.db'))
    t = dt.datetime(2026, 12, 10, 9, 30).timestamp()
    log.add('alice', t, 0.97)
    log.add('bob', t + 5, 0.88)
    log.add('carol', t + 86400, 0.9)
    assert [r[0] for r in log.on_day('2026-12-10')] == ['alice', 'bob']
    assert log.on_day('2026-12-11')[0][0] == 'carol'
    log.close()


def test_log_rejects_bad_date(tmp_path):
    import pytest
    log = AttendanceLog(str(tmp_path / 'att.db'))
    with pytest.raises(ValueError):
        log.on_day('10.12.2026')
