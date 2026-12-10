"""Attendance logic: temporal voting, cooldown and an SQLite log.

The standalone app made its decision from one frame when "login" was clicked.
Here frames arrive continuously, so a person is marked present only after they
are recognized AND judged live in `min_consecutive` frames in a row. One spoofed
or misrecognized frame cannot log anyone.
"""
import datetime as dt
import os
import sqlite3
from typing import Dict, List, Optional, Tuple

from .recognizer import UNKNOWN


class TemporalVoter:
    def __init__(self, min_consecutive: int = 5, max_gap_s: float = 1.0, cooldown_s: float = 300.0):
        self.min_consecutive = min_consecutive
        self.max_gap_s = max_gap_s
        self.cooldown_s = cooldown_s
        self._streak: Dict[str, Tuple[int, float]] = {}   # name -> (count, last_seen)
        self._last_logged: Dict[str, float] = {}

    def update(self, t: float, observations: List[Tuple[str, bool]]) -> List[str]:
        """Feed one frame of (identity, is_live) pairs at time t (seconds). Returns names to log now."""
        to_log = []
        # A name counts once per frame, even if two boxes matched the same person.
        seen_live = {name for name, is_live in observations if is_live and name != UNKNOWN}
        for name in sorted(seen_live):
            count, last = self._streak.get(name, (0, t))
            count = count + 1 if (t - last) <= self.max_gap_s else 1
            self._streak[name] = (count, t)
            if count >= self.min_consecutive and self._cooled_down(name, t):
                self._last_logged[name] = t
                to_log.append(name)
        # A frame where a tracked person is missing or not live breaks their streak.
        for name in list(self._streak):
            if name not in seen_live:
                del self._streak[name]
        return to_log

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
