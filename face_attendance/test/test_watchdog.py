from face_attendance.watchdog import InputWatchdog


class FakeClock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def test_warns_once_when_nothing_arrives_after_start():
    clock = FakeClock()
    w = InputWatchdog(5.0, clock)
    clock.t += 4.9
    assert w.check() is None
    clock.t += 0.2
    assert 'since start' in w.check()
    clock.t += 10.0
    assert w.check() is None  # no repeated warnings


def test_warns_when_stream_stops_and_reports_recovery():
    clock = FakeClock()
    w = InputWatchdog(5.0, clock)
    assert w.feed() is None
    clock.t += 3.0
    assert w.feed() is None
    clock.t += 6.0
    assert w.check() == 'No images received for 6 s.'
    assert w.feed() == 'Images are arriving again.'
    assert w.feed() is None
    clock.t += 5.0
    assert w.check() is not None  # warns again after a second outage


def test_disabled_with_zero_timeout():
    clock = FakeClock()
    w = InputWatchdog(0.0, clock)
    clock.t += 1000.0
    assert w.check() is None
