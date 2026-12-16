"""Reusing names: who is embedded again, and when an inherited name may reach the attendance log."""
import pytest

from face_attendance.attendance import Observation, TemporalVoter
from face_attendance.detector import Box
from face_attendance.identity_cache import Identity, IdentityCache, iou
from face_attendance.recognizer import UNKNOWN

DESK = Box(200, 150, 120, 120)


class Pipeline:
    """Cache and vote, fed with what is really in front of the camera: (person, box, is_live) per face."""

    def __init__(self, reuse_s=0.75):
        self.cache = IdentityCache(reuse_s)
        self.voter = TemporalVoter(5, 1.0, 300.0, 1.5, 0.6)
        self.embedded = 0
        self.shown = []             # names per frame, as published
        self.events = []            # (t, name)

    def frame(self, t, *faces):
        who = self.cache.lookup(t, [f[1] for f in faces])
        self.embedded += who.count(None)
        who = [w or Identity(f[0], 0.3, t, f[1]) for w, f in zip(who, faces)]
        self.cache.store(who)
        self.shown.append([w.name for w in who])
        self.events += [(t, n) for n in self.voter.update(t, [
            Observation(w.name, f[2], 0.9 if f[2] else 0.0, t == w.stamp, f[1]) for w, f in zip(who, faces)])]

    def play(self, t0, seconds, *faces, fps=10.0):
        n = round(seconds * fps)
        for i in range(n):
            self.frame(t0 + i / fps, *faces)
        return t0 + n / fps


def test_iou():
    assert iou(DESK, DESK) == 1.0
    assert iou(DESK, Box(400, 150, 120, 120)) == 0.0
    assert iou(Box(0, 0, 10, 10), Box(5, 0, 10, 10)) == pytest.approx(50 / 150)


def test_off_embeds_every_face():
    p = Pipeline(reuse_s=0.0)
    p.play(0.0, 2.0, ('p0', DESK, True))
    assert p.embedded == 20 and p.events == [(1.5, 'p0')]


def test_a_face_that_stays_is_embedded_once_per_interval():
    p = Pipeline()
    p.play(0.0, 4.0, ('p0', DESK, True))
    assert p.embedded == 5                              # at 0.0, 0.8, 1.6, 2.4 and 3.2 s
    assert p.events == [(1.5, 'p0')]                    # as early as without reuse, on an inherited name


@pytest.mark.parametrize('box', [Box(270, 150, 120, 120), Box(160, 110, 200, 200), Box(230, 180, 60, 60)])
def test_a_moved_or_resized_box_is_embedded_again(box):
    cache = IdentityCache(0.75)
    cache.store([Identity('p0', 0.3, 0.0, DESK)])
    assert cache.lookup(0.1, [DESK])[0].name == 'p0'
    assert cache.lookup(0.1, [box]) == [None]


def test_slow_drift_is_compared_with_the_embedded_box():
    cache = IdentityCache(10.0)
    cache.store([Identity('p0', 0.3, 0.0, DESK)])
    reused = []
    for i in range(1, 12):
        who = cache.lookup(i * 0.1, [Box(DESK.x + 6 * i, DESK.y, DESK.w, DESK.h)])
        reused.append(who[0] is not None)
        if who[0] is None:
            break
        cache.store(who)
    assert reused == [True] * 6 + [False]               # 42 px of 120: overlap below one half


def test_unknown_is_never_reused():
    p = Pipeline()
    p.frame(0.0, (UNKNOWN, DESK, True))                 # one bad frame of p0
    p.frame(0.1, ('p0', DESK, True))
    assert p.shown == [[UNKNOWN], ['p0']]


def test_time_going_back_is_not_reused():
    cache = IdentityCache(0.75)
    cache.store([Identity('p0', 0.3, 100.0, DESK)])
    assert cache.lookup(5.0, [DESK]) == [None]


@pytest.mark.parametrize('swap, p0_logged', [(0.3, False), (0.7, False), (0.8, False), (0.9, True), (1.4, True)])
def test_another_live_person_takes_over_the_same_box(swap, p0_logged):
    """p0 is only logged if identified twice (0.0 and 0.8 s) before leaving; p1 always needs a streak of their own."""
    p = Pipeline()
    t = p.play(0.0, swap, ('p0', DESK, True))
    p.play(t, 4.0, ('p1', DESK, True))
    first = 1.6 if swap > 0.8 else 0.8                  # the first fresh identification after the swap
    assert ['p0'] in p.shown[round(swap * 10):round(first * 10)] or swap == 0.8
    assert [n for _, n in p.events] == (['p0', 'p1'] if p0_logged else ['p1'])
    assert p.events[-1][0] == pytest.approx(first + 1.5)
    if p0_logged:
        assert p.events[0][0] == pytest.approx(1.5)


@pytest.mark.parametrize('who', ['p0', 'p1', UNKNOWN])
@pytest.mark.parametrize('swap', [0.3, 0.9, 1.4])
def test_a_photo_that_takes_over_the_box_is_never_logged(who, swap):
    p = Pipeline()
    t = p.play(0.0, swap, ('p0', DESK, True))
    p.play(t, 4.0, (who, DESK, False))
    assert p.events == []


def test_a_live_stranger_after_one_identification_is_never_logged():
    p = Pipeline()
    t = p.play(0.0, 0.7, ('p0', DESK, True))
    p.play(t, 4.0, (UNKNOWN, DESK, True))
    assert p.events == []


def test_two_people_apart_are_logged_each_for_themselves():
    p = Pipeline()
    p.play(0.0, 4.0, ('p0', DESK, True), ('p1', Box(500, 150, 120, 120), True))
    assert p.events == [(1.5, 'p0'), (1.5, 'p1')]


def test_a_photo_next_to_a_live_person_does_not_use_their_name():
    p = Pipeline()
    p.play(0.0, 4.0, ('p0', DESK, True), ('p1', Box(500, 150, 120, 120), False))
    assert p.events == [(1.5, 'p0')]


def test_two_people_close_together_change_places():
    p = Pipeline()
    left, right = DESK, Box(340, 150, 120, 120)
    t = p.play(0.0, 1.0, ('p0', left, True), ('p1', right, False))
    p.play(t, 3.0, ('p1', left, False), ('p0', right, True))
    assert p.embedded == 80                             # both, in every frame
    assert p.events == [(1.5, 'p0')]                    # p0 was live all the time, p1 is a photo


def test_live_stranger_after_a_photo_of_p0_is_not_logged_as_p0():
    p = Pipeline()
    t = p.play(0.0, 3.0, ('p0', DESK, False))
    p.play(t, 4.0, (UNKNOWN, DESK, True))
    assert p.events == []


def test_two_faces_crossing_are_both_embedded_again():
    p = Pipeline()
    n = 8                                               # they change sides within 0.7 s
    for i in range(n):
        a, b = 40 + 60 * i, 40 + 60 * (n - 1 - i)
        p.frame(i / 10, ('p0', Box(a, 150, 120, 120), True), ('p1', Box(b, 150, 120, 120), True))
    assert p.shown == [['p0', 'p1']] * n


def test_a_second_face_nearby_stops_reuse():
    cache = IdentityCache(0.75)
    far, near = Box(500, 150, 100, 100), Box(350, 150, 120, 120)
    cache.store([Identity('p0', 0.3, 0.0, DESK)])
    assert cache.lookup(0.1, [DESK, far])[0].name == 'p0'
    assert cache.lookup(0.1, [DESK, near]) == [None, None]


def test_leaving_and_returning_is_identified_again():
    p = Pipeline()
    t = p.play(0.0, 0.3, ('p0', DESK, True))
    p.frame(t)                                          # one frame without the face is enough
    p.frame(t + 0.1, ('p1', DESK, True))
    assert p.shown[-1] == ['p1']
    q = Pipeline()
    q.play(0.0, 0.3, ('p0', DESK, True))
    q.frame(1.2, ('p1', DESK, True))                    # no frames at all for 1 s
    assert q.shown[-1] == ['p1']


REUSED, FRESH = Observation('p0', True, 0.9, fresh=False), Observation('p0', True, 0.9)


def test_vote_needs_a_fresh_name_to_start():
    v = TemporalVoter(min_consecutive=2)
    assert v.update(0.0, [REUSED]) == []
    assert v.streak_start('p0') is None
    assert v.update(0.1, [FRESH]) == []
    assert v.update(0.2, [FRESH]) == ['p0']


def test_vote_logs_a_reused_name_only_after_two_fresh_ones():
    v = TemporalVoter(min_consecutive=3)
    assert [v.update(t / 10, [o]) for t, o in enumerate([FRESH, REUSED, REUSED, REUSED])] == [[]] * 4
    v = TemporalVoter(min_consecutive=3)
    assert [v.update(t / 10, [o]) for t, o in enumerate([FRESH, FRESH, REUSED])] == [[], [], ['p0']]


@pytest.mark.parametrize('other', [UNKNOWN, 'p1'])
def test_vote_needs_a_fresh_name_after_another_identification(other):
    v = TemporalVoter(min_consecutive=4)
    frames = [FRESH, FRESH, Observation(other, True, 0.9), REUSED, REUSED, FRESH]
    assert [v.update(t / 10, [o]) for t, o in enumerate(frames)] == [[], [], [], [], [], ['p0']]


def test_vote_keeps_the_streak_of_somebody_who_moved_aside():
    v = TemporalVoter(min_consecutive=9)
    aside = Box(400, 150, 120, 120)
    v.update(0.0, [Observation('p0', True, 0.9, True, DESK)])
    v.update(0.1, [Observation('p1', True, 0.9, True, DESK), Observation('p0', True, 0.9, True, aside)])
    assert v.streak_start('p0') == 0.0
    v.update(0.2, [Observation('p1', True, 0.9, True, aside)])
    assert v.streak_start('p0') is None


def test_simulation_on_saved_results():
    from face_attendance import evaluation as ev

    def face(name, live=0.9):
        return ev.Face(120, 0.9, name, 0.3, live, 200, 150, 120)

    frames = [ev.Frame(i, i / 10, [face('p0' if i < 14 else 'p1')]) for i in range(60)]
    off = ev.simulate_voter(frames, ev.Settings())
    on = ev.Settings(identity_reuse_s=0.75)
    assert [e['identity'] for e in off] == ['p1'] and off[0]['t'] == pytest.approx(2.9)
    events = ev.simulate_voter(frames, on)
    assert [(e['identity'], e['t']) for e in events] == [('p0', pytest.approx(1.5)), ('p1', pytest.approx(3.1))]
    _, stats = ev.reuse_votes(frames, on)
    assert (stats.faces, stats.faces - stats.reused) == (60, 8)
    assert (stats.wrong_person, stats.unknown_as_known) == (2, 0)
    assert stats.longest_wrong_s == pytest.approx(0.1)
    text = ev.format_summary({}, frames, on, voter_fps=10.0)
    assert 'names reused for 52 of 60 faces; wrong person 2' in text and 'without reuse: 1 event(s)' in text
