"""Tests for the fixed-rate bag player of the latency benchmark (its pure functions, no ROS)."""
import importlib.util
import os
import struct

import pytest

SCRIPT = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'scripts', 'paced_play.py')
if not os.path.exists(SCRIPT):
    pytest.skip('scripts/ is not next to the package', allow_module_level=True)
spec = importlib.util.spec_from_file_location('paced_play', SCRIPT)
pp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pp)


def test_slots_pick_the_first_image_at_or_after_each_slot():
    frames = [(i / 30, i) for i in range(31)]                        # 30 Hz for 1 s
    assert list(pp.slots(frames, 10)) == [(k, 3 * k) for k in range(11)]
    assert pp.slots_per_pass(1.0, 10) == 11


def test_a_gap_in_the_recording_does_not_change_the_rate():
    frames = [(0.0, 'a'), (0.35, 'b'), (0.4, 'c')]
    assert list(pp.slots(frames, 10)) == [(0, 'a'), (1, 'b'), (2, 'b'), (3, 'b'), (4, 'c')]


@pytest.mark.parametrize('duration', [0.0, 0.95, 57.57, 57.6])
def test_slots_per_pass_matches_the_slots(duration):
    frames = [(duration * i / 100, i) for i in range(101)]
    assert len(list(pp.slots(frames, 10))) == pp.slots_per_pass(duration, 10)


def test_stamp_is_replaced_and_the_rest_kept():
    data = b'\x00\x01\x00\x00' + struct.pack('<iI', 5, 6) + b'image bytes'
    out = pp.with_stamp(data, 12_000_000_034)
    assert struct.unpack_from('<iI', out, 4) == (12, 34)
    assert out[:4] == data[:4] and out[12:] == data[12:]
