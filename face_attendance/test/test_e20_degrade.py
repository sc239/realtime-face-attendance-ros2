"""Tests for the E20 degradation sweep scripts (scripts/e20_degrade.py, scripts/e20_report.py): no models, no clips."""
import importlib.util
import os

import numpy as np
import pytest

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPTS = os.path.join(HERE, '..', '..', 'scripts')
if not os.path.exists(os.path.join(SCRIPTS, 'e20_degrade.py')):
    pytest.skip('scripts/ is not next to the package', allow_module_level=True)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


dg = _load('e20_degrade')
rp = _load('e20_report')

ALL_LEVELS = ['base'] + [lv for _, levels, _, _ in dg.FAMILIES for lv in levels]


@pytest.fixture
def frame():
    rng = np.random.default_rng(0)
    img = rng.integers(0, 256, (48, 64, 3), dtype=np.uint8)
    img[0, 0] = 0
    img[0, 1] = 255
    return img


def test_gamma_one_is_the_identity(frame):
    assert np.array_equal(dg.degrade('gamma1.0', frame, 7), frame)


def test_base_and_crf_levels_leave_the_frame_alone(frame):
    for lv in ('base', 'crf28'):
        assert dg.degrade(lv, frame, 0) is frame


def test_a_fixed_seed_gives_identical_noise(frame):
    a = dg.degrade('dim2', frame, 123)
    assert np.array_equal(a, dg.degrade('dim2', frame, 123))
    assert not np.array_equal(a, dg.degrade('dim2', frame, 124))


@pytest.mark.parametrize('level', ALL_LEVELS)
def test_shape_and_dtype_stay_and_values_stay_in_range(frame, level):
    out = dg.degrade(level, frame, 5)
    assert out.shape == frame.shape and out.dtype == np.uint8
    assert out.min() >= 0 and out.max() <= 255


def test_levels_move_the_picture_the_intended_way(frame):
    grey = frame.mean()
    assert dg.degrade('gamma2.2', frame, 0).mean() < grey
    assert dg.degrade('gain2.0', frame, 0).mean() > grey
    assert dg.degrade('contrast0.5', frame, 0).std() < frame.std()
    warm = dg.degrade('warm', frame, 0)
    assert warm[..., 2].mean() > frame[..., 2].mean() and warm[..., 0].mean() < frame[..., 0].mean()
    ramp = dg.degrade('ramp0.15', frame, 0).astype(float)
    assert ramp[:, -1].mean() < 0.2 * frame[:, -1].astype(float).mean() + 1


def test_an_unknown_level_is_refused(frame):
    with pytest.raises(ValueError):
        dg.degrade('fog1', frame, 0)


def test_noise_estimate_is_zero_on_a_flat_image_and_grows_with_noise():
    flat = np.full((40, 40), 100, np.uint8)
    assert dg.noise_sigma(flat) == 0.0
    noisy = np.clip(100 + np.random.default_rng(1).normal(0, 8, flat.shape), 0, 255).astype(np.uint8)
    assert 5 < dg.noise_sigma(noisy) < 11


def test_follow_up_when_events_rise_or_live_share_rises_by_more_than_5_points():
    base = {'events_3': 0, 'events_5': 0, 'live_share': 0.10}
    assert not dg.needs_follow_up({'events_3': 0, 'events_5': 0, 'live_share': 0.14}, base)
    assert dg.needs_follow_up({'events_3': 1, 'events_5': 0, 'live_share': 0.10}, base)
    assert dg.needs_follow_up({'events_3': 0, 'events_5': 0, 'live_share': 0.16}, base)


def _real(fam, lv, clip, det=1.0, live=1.0):
    return {'family': fam, 'level': lv, 'clip': clip, 'every': 3, 'kind': 'real', 'detection': det,
            'live_share': live, 'unknown_share': 0.0, 'first_3': 1.7, 'first_10': 1.5,
            'median_2.7': 0.9, 'median_4x': 0.9}


def _att(fam, lv, clip, events):
    return {'family': fam, 'level': lv, 'clip': clip, 'every': 3, 'kind': 'att', 'detection': 1.0,
            'live_share': 0.0, 'unknown_share': 0.0, 'events_3': events, 'events_5': events, 'events_10': events}


def test_report_finds_the_breaking_level_and_the_safety_finding():
    runs = [_real('base', 'base', c) for c in rp.REAL] + [_att('base', 'base', c, 0) for c in rp.ATT]
    for k, c in enumerate(rp.REAL):   # gamma1.6: 2 of 6 below 90 %; gamma2.2: 3 of 6
        runs.append(_real('F2', 'gamma1.6', c, det=0.5 if k < 2 else 1.0))
        runs.append(_real('F2', 'gamma2.2', c, live=0.5 if k < 3 else 1.0))
        runs.append(_real('F2', 'gamma3.0', c))
    runs += [_att('F2', lv, c, 2 if (lv == 'gamma3.0' and c == 'spoof_screen_close_P0') else 0)
             for lv in ('gamma1.6', 'gamma2.2', 'gamma3.0') for c in rp.ATT]
    R = {(r['family'], r['level'], r['clip'], r['every']): r for r in runs}
    txt = rp.report(R)
    verdict = {ln.split()[0]: ln for ln in txt.split('Breaking point')[1].split('Safety findings')[0].splitlines()[1:] if ln.startswith('  F')}
    assert verdict['F2'].endswith('breaks at level 2 (gamma2.2)')
    assert verdict['F1'].endswith('not finished')
    assert 'F2 gamma3.0 spoof_screen_close_P0: events_3 2 where the base run has 0' in txt
