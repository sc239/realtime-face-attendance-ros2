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
