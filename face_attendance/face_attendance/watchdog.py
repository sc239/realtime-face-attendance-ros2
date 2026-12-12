"""Detects when an input stream stops, without depending on ROS."""
import time


class InputWatchdog:
    """Reports once when no input has arrived for `timeout_s`, and once when input comes back.

    Call `feed()` for every message and `check()` periodically (e.g. from a 1 s timer).
    A timeout of 0 or less disables it.
    """

    def __init__(self, timeout_s: float, clock=time.monotonic):
        self.timeout_s = timeout_s
        self._clock = clock
        self._start = clock()
        self._last = None
        self._stale = False

    def feed(self):
        """Record one message. Returns a recovery message if input had been reported missing."""
        self._last = self._clock()
        if self._stale:
            self._stale = False
            return 'Images are arriving again.'
        return None

    def check(self):
        """Returns a warning the first time input has been missing for `timeout_s`, otherwise None."""
        if self.timeout_s <= 0 or self._stale:
            return None
        since = self._clock() - (self._last if self._last is not None else self._start)
        if since < self.timeout_s:
            return None
        self._stale = True
        if self._last is None:
            return f'No images received in {since:.0f} s since start.'
        return f'No images received for {since:.0f} s.'
