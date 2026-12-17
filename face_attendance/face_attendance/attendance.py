"""Attendance logic: temporal voting, cooldown and an SQLite log.

The standalone app made its decision from one frame when "login" was clicked.
Here frames arrive continuously, so a person is marked present only after an
unbroken streak of frames in which they are recognized AND judged live. The
streak must be long in frames (`min_consecutive`) AND in time (`min_streak_s`),
and its mean liveness must reach `min_mean_liveness`. One spoofed or
misrecognized frame cannot log anyone.

What breaks a streak: a frame where the person is recognized but judged NOT
live, or no live sighting for longer than `max_gap_s`. A frame where the person
is simply not seen (no detection, "unknown" at an extreme pose, or too far away
for a liveness verdict, which the caller leaves out) is neutral:
single-frame detection dropouts are common (about 1 frame in 3 in some clips)
and must not restart the clock, or a faster pipeline would make real people
wait longer while not making spoofs any harder.

The time condition keeps the vote independent of the frame rate: 5 frames take
about 1.7 s at 3 fps but only 0.13 s at 30 fps, so a frame-count vote gets
weaker every time the pipeline gets faster.

When the recognition node reuses names (`identity_reuse_s`), a name can be up to
that old. Only a fresh identification may then start a streak. An event may be
logged on a frame with a reused name if the streak has at least
`MIN_FRESH` fresh identifications and all of them gave that name. So a
person (or a photo) that takes over somebody's place can inherit the name for a
moment, but is logged under it only if the real person was identified
`MIN_FRESH` times, live, in the same unbroken streak.

Optional (`max_mean_distance`, default 0 = off): the mean match distance of the streak's frames must be at
most this. The frame tolerance still decides each frame; the cap asks that the streak as a whole is a close
match. Offline (handoff 30, E42, D64) a cap of 0.50 removed every log of one real person under the name of
another (a look-alike pair, at `match_tolerance` 0.6) and delayed no genuine log in the stored recordings.
"""
import datetime as dt
import os
import sqlite3
from dataclasses import dataclass
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from .detector import Box
from .identity_cache import iou
from .recognizer import UNKNOWN

SAME_PLACE_IOU = 0.5
MIN_FRESH = 2                       # fresh identifications behind an event on a frame with a reused name


class Observation(NamedTuple):
    """One face of a frame, as the vote sees it."""

    name: str
    is_live: bool
    liveness: Optional[float] = None
    fresh: bool = True              # identified on this frame, not reused from an earlier one
    box: Optional[Box] = None
    distance: Optional[float] = None    # match distance to the named person (None or negative: not known)


@dataclass
class _Streak:
    count: int
    start: float
    last: float
    score_sum: float = 0.0
    scored: int = 0
    box: Optional[Box] = None
    fresh: int = 0                  # frames of the streak with a fresh identification
    distance_sum: float = 0.0       # match distances of the streak's frames that had one
    distanced: int = 0
    doubted: bool = False           # while the name was out of view, a face was identified as somebody else or unknown


class TemporalVoter:
    """Decides when a person is present.

    `update` takes one frame of observations: `Observation` or a plain tuple with at least its first two fields.
    A name fires when its live streak (see the module docstring for what breaks one) has at least
    `min_consecutive` frames, spans at least `min_streak_s` seconds from its first to its latest frame,
    and has a mean liveness of at least `min_mean_liveness` (scores given as the third element; frames
    without one are not averaged). With `min_streak_s` 0 and `min_mean_liveness` 0 only the frame count
    is checked. With `max_mean_distance` above 0 the mean match distance of the streak (frames that carry
    one) must also be at most that value.

    Frames with a reused name (`fresh` False) extend a streak but cannot start one. They can fire only if the streak
    has `MIN_FRESH` fresh identifications and is not doubted: a fresh "unknown" or other name in a frame without
    this name means that the next event needs a fresh identification again. If another known person is identified
    in the place where a name was last seen, the streak of that name ends.
    """

    def __init__(self, min_consecutive: int = 5, max_gap_s: float = 1.0, cooldown_s: float = 300.0,
                 min_streak_s: float = 0.0, min_mean_liveness: float = 0.0, max_mean_distance: float = 0.0):
        self.min_consecutive = min_consecutive
        self.max_gap_s = max_gap_s
        self.cooldown_s = cooldown_s
        self.min_streak_s = min_streak_s
        self.min_mean_liveness = min_mean_liveness
        self.max_mean_distance = max_mean_distance
        self._streak: Dict[str, _Streak] = {}
        self._last_logged: Dict[str, float] = {}

    def update(self, t: float, observations: Sequence[tuple]) -> List[str]:
        """Feed one frame at time t (seconds). Returns names to log now."""
        to_log = []
        # A name counts once per frame, even if two boxes matched the same person (best score kept).
        live: Dict[str, Observation] = {}
        fresh = set()
        spoofed = set()
        seen = [Observation(*obs) for obs in observations]
        known = [o for o in seen if o.name != UNKNOWN]
        self._drop_replaced(known)
        names = {o.name for o in known}
        for name, st in self._streak.items():
            if name not in names and any(o.fresh for o in seen):
                st.doubted = True
        for o in known:
            if not o.is_live:
                spoofed.add(o.name)
                continue
            if o.fresh:
                fresh.add(o.name)
            best = live.get(o.name)
            if best is None or (o.liveness is not None and (best.liveness is None or o.liveness > best.liveness)):
                live[o.name] = o
        for name in sorted(set(live) - spoofed):
            st = self._streak.get(name)
            if st is None or (t - st.last) > self.max_gap_s:
                if name not in fresh:
                    continue
                st = _Streak(0, t, t)
            st.count += 1
            st.last = t
            st.fresh += name in fresh
            st.box = live[name].box
            if live[name].liveness is not None:
                st.score_sum += float(live[name].liveness)
                st.scored += 1
            if live[name].distance is not None and live[name].distance >= 0.0:
                st.distance_sum += float(live[name].distance)
                st.distanced += 1
            self._streak[name] = st
            sure = name in fresh or (st.fresh >= MIN_FRESH and not st.doubted)
            if sure and self._ready(st) and self._cooled_down(name, t):
                self._last_logged[name] = t
                to_log.append(name)
        # Seen but not live breaks the streak, also when another box of the same name was live.
        # Not seen at all is neutral until max_gap_s has passed.
        for name in list(self._streak):
            if name in spoofed or (t - self._streak[name].last) > self.max_gap_s:
                del self._streak[name]
        return to_log

    def streak_start(self, name: str) -> Optional[float]:
        """Start time of the current live streak of `name`, or None."""
        st = self._streak.get(name)
        return None if st is None else st.start

    def _drop_replaced(self, known: Sequence[Observation]) -> None:
        """End the streak of a name that is gone while somebody else was just identified in its place."""
        names = {o.name for o in known}
        for o in known:
            if not o.fresh or o.box is None:
                continue
            for name in list(self._streak):
                box = self._streak[name].box
                if name not in names and box is not None and iou(o.box, box) >= SAME_PLACE_IOU:
                    del self._streak[name]

    def _ready(self, st: _Streak) -> bool:
        if st.count < self.min_consecutive or (st.last - st.start) < self.min_streak_s - 1e-9:
            return False
        if st.scored and st.score_sum / st.scored < self.min_mean_liveness:
            return False
        return not (self.max_mean_distance > 0.0 and st.distanced
                    and st.distance_sum / st.distanced > self.max_mean_distance)

    def _cooled_down(self, name: str, t: float) -> bool:
        last = self._last_logged.get(name)
        return last is None or (t - last) >= self.cooldown_s


class AttendanceLog:
    def __init__(self, db_path: str):
        db_path = os.path.expanduser(db_path)
        os.makedirs(os.path.dirname(db_path) or '.', exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute(
            'CREATE TABLE IF NOT EXISTS attendance ('
            ' id INTEGER PRIMARY KEY AUTOINCREMENT,'
            ' identity TEXT NOT NULL,'
            ' stamp REAL NOT NULL,'            # unix time
            ' day TEXT NOT NULL,'              # YYYY-MM-DD, local time
            ' liveness REAL NOT NULL)')
        self._conn.execute('CREATE INDEX IF NOT EXISTS idx_day ON attendance(day)')
        self._conn.commit()

    def add(self, identity: str, stamp: float, liveness: float) -> None:
        day = dt.datetime.fromtimestamp(stamp).strftime('%Y-%m-%d')
        self._conn.execute('INSERT INTO attendance(identity, stamp, day, liveness) VALUES (?, ?, ?, ?)',
                           (identity, stamp, day, liveness))
        self._conn.commit()

    def on_day(self, day: Optional[str] = None) -> List[Tuple[str, float, float]]:
        """[(identity, unix_stamp, liveness)] for a YYYY-MM-DD day (default today)."""
        day = day or dt.date.today().strftime('%Y-%m-%d')
        dt.datetime.strptime(day, '%Y-%m-%d')  # raises ValueError on bad input
        rows = self._conn.execute(
            'SELECT identity, stamp, liveness FROM attendance WHERE day = ? ORDER BY stamp', (day,))
        return list(rows)

    def close(self) -> None:
        self._conn.close()
