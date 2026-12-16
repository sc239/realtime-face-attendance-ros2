import pickle

import numpy as np
import pytest

from face_attendance.recognizer import FaceDatabase, UNKNOWN


def unit(seed):
    v = np.random.default_rng(seed).normal(size=128)
    return v / np.linalg.norm(v)


def test_empty_db_returns_unknown(tmp_path):
    db = FaceDatabase(str(tmp_path))
    assert db.match(unit(0)) == (UNKNOWN, -1.0)


def test_match_within_tolerance(tmp_path):
    db = FaceDatabase(str(tmp_path), tolerance=0.6)
    db.add('alice', unit(1))
    name, dist = db.match(unit(1) + 0.01)
    assert name == 'alice' and dist < 0.2
    assert db.match(unit(2))[0] == UNKNOWN  # random unit vectors are ~1.4 apart


def test_picks_closest_not_first(tmp_path):
    # The standalone app returned the first file under tolerance; this returns the closest.
    db = FaceDatabase(str(tmp_path), tolerance=0.6)
    base = unit(3)
    db.add('aaa_first', base + 0.04)
    db.add('zzz_closest', base + 0.001)
    assert db.match(base)[0] == 'zzz_closest'


def test_loads_legacy_pickle_db(tmp_path):
    emb = unit(4)
    with open(tmp_path / 'swarnava.pickle', 'wb') as f:
        pickle.dump(emb, f)
    db = FaceDatabase(str(tmp_path))
    assert db.names == ['swarnava']
    assert db.match(emb)[0] == 'swarnava'


def test_persists_across_instances(tmp_path):
    FaceDatabase(str(tmp_path)).add('bob', unit(5))
    assert FaceDatabase(str(tmp_path)).names == ['bob']


@pytest.mark.parametrize('bad', ['', '../evil', 'a/b', UNKNOWN, 'x' * 65])
def test_rejects_unsafe_names(tmp_path, bad):
    with pytest.raises(ValueError):
        FaceDatabase(str(tmp_path)).add(bad, unit(6))


def test_several_samples_match_on_the_closest(tmp_path):
    db = FaceDatabase(str(tmp_path), tolerance=0.6)
    db.add('alice', unit(1))
    db.add('bob', unit(2))
    assert db.match(unit(7))[0] == UNKNOWN
    db.add('alice', unit(7), keep_samples=True)
    for again in (db, FaceDatabase(str(tmp_path))):
        assert again.names == ['alice', 'bob'] and len(again) == 2
        assert (again.samples('alice'), again.samples('bob'), again.samples('eve')) == (2, 1, 0)
        assert [again.match(unit(i))[0] for i in (1, 7, 2)] == ['alice', 'alice', 'bob']
        assert again.closest(unit(7) + 0.001)[0] == 'alice'
    db.add('alice', unit(1))                # without keep_samples a person is replaced, as before
    assert db.samples('alice') == 1 and db.match(unit(7))[0] == UNKNOWN
