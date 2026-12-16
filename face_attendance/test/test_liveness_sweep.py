"""Tests for the comparison of liveness settings over labelled clips (no models needed)."""
import csv
import os

import pytest

from face_attendance import evaluation as ev
from face_attendance import liveness_models as lm
from face_attendance import liveness_sweep as ls

HERE = os.path.dirname(__file__)
NAMES = ['2.7 V2', '4 V1SE']
RATES = [10.0, 0.0]


def write_run(folder, name, scores, width=120, fps=30.0):
    """One face per frame; scores: list of (score of the 2.7x model, score of the 4x model)."""
    with open(folder / f'{name}.csv', 'w', newline='') as f, open(folder / f'{name}_models.csv', 'w', newline='') as m:
        run, models = csv.writer(f), csv.writer(m)
        run.writerow(ev.RESULT_FIELDS)
        models.writerow(lm.fields(NAMES))
        for i, (a, b) in enumerate(scores):
            run.writerow([i, i / fps, 0, 5, 6, width, width, 0.9, 'p0', 0.3, (a + b) / 2])
            models.writerow([i, i / fps, 0, 5, 6, width, width, 0.9, (a + b) / 2, 0, a, 1 - a, 2.7, 0, b, 1 - b, 4])


def run_sweep(folder, labels, settings, **kw):
    clips = ls.load(str(folder), labels, sorted({x.fusion for x in settings}))
    results = ls.sweep(clips, labels, settings, ev.Settings(), RATES)
    return results, ls.format_sweep(settings, results, RATES, **kw)


def test_fuse():
    assert ls.fuse(0.2, 0.8, 'mean') == pytest.approx(0.5)
    assert ls.fuse(0.2, 0.8, 'min') == 0.2
    assert ls.fuse(0.2, 0.8, 'w4=0.75') == pytest.approx(0.65)
    for bad in ('max', 'w4=1.5'):
        with pytest.raises(ValueError):
            ls.fuse(0.2, 0.8, bad)


def test_min_stops_a_fake_that_one_model_accepts(tmp_path):
    write_run(tmp_path, 'fake', [(0.9, 0.4)] * 90)
    write_run(tmp_path, 'real', [(0.9, 0.9)] * 90)
    labels = [ls.Label('fake', 'fake', None, None), ls.Label('real', 'real', None, None)]
    results, text = run_sweep(tmp_path, labels, [ls.Setting(0.5, 0.6, 'mean'), ls.Setting(0.5, 0.6, 'min')])
    assert all(n > 0 for n in results[0]['fake'].events) and results[0]['fake'].live == 90
    assert results[1]['fake'].events == [0, 0] and results[1]['fake'].live == 0
    assert results[1]['real'].first == pytest.approx([1.5, 1.5])
    assert 'FAIL (1): fake:' in text and text.endswith('PASS')


def test_real_faces_must_stay_live_and_early(tmp_path):
    write_run(tmp_path, 'real', [(0.6, 0.7)] * 45 + [(0.9, 0.9)] * 60)
    labels = [ls.Label('real', 'real', None, None)]
    settings = [ls.Setting(0.5, 0.6, 'mean'), ls.Setting(0.7, 0.6, 'mean'), ls.Setting(0.95, 0.6, 'mean')]
    results, _ = run_sweep(tmp_path, labels, settings)
    assert ls.failures(results[0], results[0]) == []
    later = ls.failures(results[1], results[0])
    assert later == ['real: 60 of 105 live at >=95 px', 'real: first event 3.0 s instead of 1.5 s']
    assert 'real: first event never instead of 1.5 s' in ls.failures(results[2], results[0])
    # A clip that is known to fail is only compared by its total.
    assert ls.failures(results[1], results[0], ['real']) == ['real: 60 live faces instead of 105']


def test_the_label_cuts_the_real_start_of_an_attack_clip(tmp_path):
    write_run(tmp_path, 'mixed', [(0.9, 0.9)] * 60 + [(0.1, 0.1)] * 60)
    results, _ = run_sweep(tmp_path, [ls.Label('mixed', 'fake', 2.0, None)], [ls.Setting(0.5, 0.6, 'mean')])
    assert (results[0]['mixed'].live, results[0]['mixed'].faces) == (0, 60)


def test_model_scores_of_another_run_are_refused(tmp_path):
    write_run(tmp_path, 'a', [(0.9, 0.9)] * 3)
    write_run(tmp_path, 'b', [(0.9, 0.9)] * 3, width=99)
    os.replace(tmp_path / 'b_models.csv', tmp_path / 'a_models.csv')
    with pytest.raises(ValueError, match='do not match'):
        ls.load(str(tmp_path), [ls.Label('a', 'real', None, None)], ['min'])


def test_labels_file_of_the_repo_is_valid():
    labels = ls.read_labels(os.path.join(HERE, '..', '..', 'docs', 'benchmarks', 'liveness_labels.csv'))
    assert {x.kind for x in labels} == {'real', 'fake'}
    assert len({x.run for x in labels}) == len(labels)
