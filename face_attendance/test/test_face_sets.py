"""Tests for throwaway face sets and for scoring a run against another set (no models)."""
import os

import numpy as np
import pytest

from face_attendance import eval_clip
from face_attendance import evaluation as ev
from face_attendance import face_sets
from face_attendance.detector import Box
from face_attendance.recognizer import FaceDatabase, UNKNOWN


def person(i):
    v = np.zeros(128)
    v[i] = 1.0
    return v


class FakeDetector:
    def __init__(self, n=1):
        self.n = n

    def detect(self, bgr):
        return [Box(10 * i, 0, 50, 50, 0.9) for i in range(self.n)]


class FakeEncoder:
    def __init__(self, vector):
        self.vector = vector

    def encode(self, rgb, boxes):
        return [self.vector for _ in boxes]


IMAGE = np.zeros((60, 80, 3), np.uint8)


@pytest.fixture
def real(tmp_path):
    """A real data folder with one enrolled face, as the node keeps it."""
    directory = tmp_path / 'fa_data' / 'faces'
    FaceDatabase(str(directory)).add('P0', person(0))
    return directory


def test_new_set_copies_the_real_faces_and_leaves_them_alone(tmp_path, real):
    before = {f.name: (f.read_bytes(), f.stat().st_mtime_ns) for f in real.iterdir()}
    db = face_sets.prepare(str(tmp_path / 'set'), str(real), str(real))
    closest = face_sets.enroll_image(db, 'P1', IMAGE, FakeDetector(), FakeEncoder(person(1)))
    assert db.names == ['P0', 'P1'] and closest == ('P0', pytest.approx(2 ** 0.5))
    assert {f.name: (f.read_bytes(), f.stat().st_mtime_ns) for f in real.iterdir()} == before


def test_the_real_data_folder_is_refused(tmp_path, real):
    link = tmp_path / 'link'
    os.symlink(real, link)
    for bad in (real, real.parent, real.parent / 'other', real / 'sub', tmp_path, link):
        with pytest.raises(ValueError):
            face_sets.prepare(str(bad), str(real), str(real))
    assert sorted(f.name for f in real.iterdir()) == ['P0.npy']


def test_other_folders_with_files_are_refused(tmp_path, real):
    other = tmp_path / 'other'
    FaceDatabase(str(other)).add('someone', person(5))
    with pytest.raises(ValueError):
        face_sets.prepare(str(other), str(real), str(real))
    assert sorted(f.name for f in other.iterdir()) == ['someone.npy']


def test_a_set_can_be_extended_but_not_overwritten(tmp_path, real):
    target = str(tmp_path / 'set')
    face_sets.enroll_image(face_sets.prepare(target, str(real)), 'P1', IMAGE, FakeDetector(), FakeEncoder(person(1)))
    again = face_sets.prepare(target, str(real), str(real))
    assert again.names == ['P1']                         # an existing set is not refilled
    with pytest.raises(ValueError):
        face_sets.enroll_image(again, 'P1', IMAGE, FakeDetector(), FakeEncoder(person(2)))
    for n in (0, 2):
        with pytest.raises(ValueError):
            face_sets.enroll_image(again, 'P2', IMAGE, FakeDetector(n), FakeEncoder(person(2)))


def make_run(tmp_path):
    """A run of 2 frames with P0 and P1 in view, scored with nobody enrolled."""
    class TwoFaces:
        def evaluate(self, bgr):
            faces = [{'x': 0, 'y': 0, 'w': 150, 'h': 150, 'det_score': 0.9, 'nearest': UNKNOWN,
                      'match_distance': -1.0, 'liveness': 0.9, 'embedding': person(i)} for i in range(2)]
            return faces, {'faces': 2, 'detect_ms': 1, 'embed_ms': 1, 'liveness_ms': 1}
    prefix = str(tmp_path / 'run')
    ev.run([(0, 0.0, IMAGE), (1, 0.1, IMAGE)], TwoFaces(), prefix + '.csv', prefix + '_timing.csv', {},
           embeddings_npz=prefix + '_embeddings.npz')
    return prefix


def test_one_run_can_be_scored_against_two_sets(tmp_path, capsys):
    prefix = make_run(tmp_path)
    one, both = FaceDatabase(str(tmp_path / 'one')), FaceDatabase(str(tmp_path / 'both'))
    one.add('P0', person(0))
    both.add('P0', person(0))
    both.add('P1', person(1))
    eval_clip.main(['summarize', prefix, '--face-db-dir', one.directory])
    assert 'P0 2, unknown 2' in capsys.readouterr().out
    eval_clip.main(['summarize', prefix, '--face-db-dir', both.directory])
    out = capsys.readouterr().out
    assert 'P0 2, P1 2' in out and 'enrolled: P0, P1' in out


def test_mistyped_face_folder_and_old_runs_are_refused(tmp_path):
    prefix = make_run(tmp_path)
    with pytest.raises(SystemExit):
        eval_clip.main(['summarize', prefix, '--face-db-dir', str(tmp_path / 'typo')])
    assert not (tmp_path / 'typo').exists()
    os.remove(prefix + '_embeddings.npz')
    FaceDatabase(str(tmp_path / 'one')).add('P0', person(0))
    with pytest.raises(SystemExit):
        eval_clip.main(['summarize', prefix, '--face-db-dir', str(tmp_path / 'one')])


def test_a_second_sample_needs_the_person_in_the_set(tmp_path, real):
    db = face_sets.prepare(str(tmp_path / 'set'), str(real), str(real))
    with pytest.raises(ValueError, match='not in'):
        face_sets.enroll_image(db, 'P1', IMAGE, FakeDetector(), FakeEncoder(person(1)), add_sample=True)
    closest = face_sets.enroll_image(db, 'P0', IMAGE, FakeDetector(), FakeEncoder(person(3)), add_sample=True)
    assert closest == ('P0', pytest.approx(2 ** 0.5)) and db.samples('P0') == 2
    assert FaceDatabase(str(real)).samples('P0') == 1
