"""Tests for the acceptance-run summariser (scripts/acceptance_summary.py): marks, the attendance log, CPU rows,
`ros2 topic hz` output and the launch log. No ROS, no camera, no faces."""
import csv
import importlib.util
import os
import sqlite3

import pytest

SCRIPT = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'scripts', 'acceptance_summary.py')
if not os.path.exists(SCRIPT):
    pytest.skip('scripts/ is not next to the package', allow_module_level=True)
spec = importlib.util.spec_from_file_location('acceptance_summary', SCRIPT)
acc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(acc)


def _db(path, rows):
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE attendance (id INTEGER PRIMARY KEY AUTOINCREMENT, identity TEXT NOT NULL, '
                 'stamp REAL NOT NULL, day TEXT NOT NULL, liveness REAL)')
    conn.executemany('INSERT INTO attendance(identity, stamp, day, liveness) VALUES (?, ?, ?, ?)',
                     [(i, t, '2027-01-01', 0.9) for i, t in rows])
    conn.commit(); conn.close()


def test_events_are_counted_per_step_with_the_first_delay(tmp_path):
    marks = str(tmp_path / 'marks.csv')
    acc.add_mark(marks, 'P0', now=100.0); acc.add_mark(marks, 'photo', now=200.0); acc.add_mark(marks, 'P1', now=300.0)
    db = str(tmp_path / 'a.db'); _db(db, [('P0', 102.5), ('P0', 150.0), ('P1', 304.0)])
    per = acc.events_per_step(acc.read_events(db), acc.read_marks(marks))
    assert per['P0'] == {'P0': (2, 2.5)}
    assert per['photo'] == {}
    assert per['P1'] == {'P1': (1, 4.0)}


def test_the_attendance_log_is_opened_read_only(tmp_path):
    db = str(tmp_path / 'a.db'); _db(db, [('P0', 1.0)])
    before = os.path.getmtime(db)
    assert acc.read_events(db) == [('P0', 1.0)]
    assert os.path.getmtime(db) == before


def test_cpu_summary_per_node(tmp_path):
    p = tmp_path / 'cpu.csv'
    with open(p, 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['unix_time', 'node', 'pid', 'cpu_cores', 'rss_mib'])
        w.writerows([[1, 'anti_spoofing_node', 7, 0.5, 300], [6, 'anti_spoofing_node', 7, 1.5, 320],
                     [11, 'anti_spoofing_node', 9, 1.0, 310]])
    cm, cx, m0, m1, mx, npid = acc.cpu_summary(str(p))['anti_spoofing_node']
    assert (round(cm, 3), cx, m0, m1, mx, npid) == (1.0, 1.5, 300, 310, 320, 2)


def test_hz_and_log_parsing(tmp_path):
    hz = tmp_path / 'hz.txt'
    hz.write_text('average rate: 29.950\n\tmin: 0.030s max: 0.040s\naverage rate: 30.012\n')
    assert acc.hz_average(str(hz)) == pytest.approx(30.012)
    (tmp_path / 'empty.txt').write_text('WARNING: topic does not appear to be published yet\n')
    assert acc.hz_average(str(tmp_path / 'empty.txt')) is None
    log = tmp_path / 'launch.log'
    log.write_text('[attendance_manager_node-3] [INFO] [1.0] [x]: Marked present: P0 (liveness 0.97)\n'
                   '[face_recognition_node-1] [WARN] [2.0] [x]: No images received\n'
                   '[anti_spoofing_node-2] [ERROR] [3.0] [x]: boom\n')
    assert acc.log_counts(str(log)) == {'marked present': 1, 'warnings': 1, 'errors': 1}
