#!/usr/bin/env python3
"""Turn an acceptance run (docs/acceptance_run.md) into numbers. Writes no image and no embedding.

    python3 scripts/acceptance_summary.py mark <step> [--marks FILE]          # note the start of a step, now
    python3 scripts/acceptance_summary.py sample --seconds 600 --out FILE     # CPU and memory per node
    python3 scripts/acceptance_summary.py report --db FILE --marks FILE [--cpu FILE] [--hz NAME=FILE ...] [--log FILE]

`report` prints, per step (from its mark to the next mark): the attendance events per identity and the first one's
delay after the mark; per node the mean and largest CPU use (cores) and the memory at the start, the end and the
largest (MiB); the average rate of each saved `ros2 topic hz` output; and from the launch log the number of
"Marked present" lines, warnings and errors. Steps, identities and rates are all it reads or prints.
"""
import argparse
import csv
import os
import re
import sqlite3
import sys
import time
from typing import Dict, List, Optional, Tuple

NODES = ('face_recognition_node', 'anti_spoofing_node', 'attendance_manager_node', 'v4l2_camera')
DEFAULT_MARKS = os.path.expanduser('~/.ros/face_attendance/acceptance_marks.csv')


# ---------- marks
def add_mark(path: str, step: str, now: Optional[float] = None) -> None:
    new = not os.path.exists(path)
    with open(path, 'a', newline='') as f:
        w = csv.writer(f)
        if new:
            w.writerow(['step', 'unix_time'])
        w.writerow([step, f'{time.time() if now is None else now:.3f}'])


def read_marks(path: str) -> List[Tuple[str, float]]:
    with open(path, newline='') as f:
        return sorted(((r['step'], float(r['unix_time'])) for r in csv.DictReader(f)), key=lambda m: m[1])


def windows(marks: List[Tuple[str, float]]) -> List[Tuple[str, float, float]]:
    """(step, start, end); the last step ends at infinity."""
    return [(s, t, marks[i + 1][1] if i + 1 < len(marks) else float('inf')) for i, (s, t) in enumerate(marks)]


# ---------- attendance log
def read_events(db: str) -> List[Tuple[str, float]]:
    conn = sqlite3.connect(f'file:{db}?mode=ro', uri=True)  # read only: the run's log is not changed
    try:
        return [(str(i), float(s)) for i, s in conn.execute('SELECT identity, stamp FROM attendance ORDER BY stamp')]
    finally:
        conn.close()


def events_per_step(events, marks) -> Dict[str, Dict[str, Tuple[int, float]]]:
    """step -> identity -> (count, delay of the first event after the step's mark in s)."""
    out: Dict[str, Dict[str, Tuple[int, float]]] = {}
    for step, t0, t1 in windows(marks):
        per: Dict[str, Tuple[int, float]] = {}
        for ident, t in events:
            if t0 <= t < t1:
                n, first = per.get(ident, (0, t - t0))
                per[ident] = (n + 1, first)
        out[step] = per
    return out


# ---------- CPU and memory
def _proc_nodes() -> Dict[int, str]:
    found = {}
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            with open(f'/proc/{pid}/cmdline', 'rb') as f:
                cmd = f.read().replace(b'\0', b' ').decode(errors='replace')
        except OSError:
            continue
        for n in NODES:
            if n in cmd and 'acceptance_summary' not in cmd:
                found[int(pid)] = n
    return found


def _ticks_rss(pid: int) -> Optional[Tuple[int, float]]:
    try:
        with open(f'/proc/{pid}/stat') as f:
            st = f.read().rsplit(')', 1)[1].split()
        with open(f'/proc/{pid}/status') as f:
            rss = next((float(x.split()[1]) / 1024 for x in f if x.startswith('VmRSS:')), 0.0)
        return int(st[11]) + int(st[12]), rss
    except (OSError, IndexError, ValueError):
        return None


def sample(out: str, seconds: float, every: float = 5.0) -> None:
    hz = os.sysconf('SC_CLK_TCK'); last: Dict[int, Tuple[float, int]] = {}; end = time.time() + seconds
    with open(out, 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['unix_time', 'node', 'pid', 'cpu_cores', 'rss_mib'])
        while time.time() < end:
            now = time.time()
            for pid, node in _proc_nodes().items():
                r = _ticks_rss(pid)
                if r is None:
                    continue
                if pid in last:
                    t_prev, k_prev = last[pid]
                    w.writerow([f'{now:.1f}', node, pid, f'{(r[0] - k_prev) / hz / (now - t_prev):.3f}', f'{r[1]:.1f}'])
                last[pid] = (now, r[0])
            f.flush()
            time.sleep(every)


def cpu_summary(path: str) -> Dict[str, Tuple[float, float, float, float, float, int]]:
    """node -> (mean cores, largest cores, MiB at start, MiB at end, largest MiB, distinct pids)."""
    rows: Dict[str, List[Tuple[float, float, float, str]]] = {}
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            rows.setdefault(r['node'], []).append((float(r['unix_time']), float(r['cpu_cores']), float(r['rss_mib']), r['pid']))
    out = {}
    for node, rs in rows.items():
        rs.sort()
        c = [x[1] for x in rs]; m = [x[2] for x in rs]
        out[node] = (sum(c) / len(c), max(c), m[0], m[-1], max(m), len({x[3] for x in rs}))
    return out


# ---------- ros2 topic hz and the launch log
def hz_average(path: str) -> Optional[float]:
    """The last 'average rate' that `ros2 topic hz` printed."""
    vals = re.findall(r'average rate:\s*([0-9.]+)', open(path, errors='replace').read())
    return float(vals[-1]) if vals else None


def log_counts(path: str) -> Dict[str, int]:
    text = open(path, errors='replace').read().splitlines()
    return {'marked present': sum('Marked present' in x for x in text),
            'warnings': sum('[WARN]' in x for x in text), 'errors': sum('[ERROR]' in x for x in text)}


def report(a) -> None:
    marks = read_marks(a.marks)
    print(f'acceptance run: {len(marks)} steps')
    print('step | identity: events (first after the mark, s)')
    for step, per in events_per_step(read_events(a.db), marks).items():
        txt = ', '.join(f'{i}: {n} ({first:.1f})' for i, (n, first) in sorted(per.items())) or 'no event'
        print(f'{step} | {txt}')
    if a.cpu:
        print('node | CPU mean / largest (cores) | memory start / end / largest (MiB) | processes')
        for node, (cm, cx, m0, m1, mx, npid) in sorted(cpu_summary(a.cpu).items()):
            print(f'{node} | {cm:.2f} / {cx:.2f} | {m0:.0f} / {m1:.0f} / {mx:.0f} | {npid}')
    for spec in a.hz or []:
        name, _, path = spec.partition('=')
        v = hz_average(path)
        print(f'rate {name}: ' + (f'{v:.2f} Hz' if v is not None else 'no average rate in the file'))
    if a.log:
        c = log_counts(a.log)
        print(f'launch log: {c["marked present"]} "Marked present", {c["warnings"]} warnings, {c["errors"]} errors')


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('mark'); m.add_argument('step'); m.add_argument('--marks', default=DEFAULT_MARKS)
    s = sub.add_parser('sample'); s.add_argument('--seconds', type=float, default=600); s.add_argument('--out', required=True)
    s.add_argument('--every', type=float, default=5.0)
    r = sub.add_parser('report'); r.add_argument('--db', required=True); r.add_argument('--marks', default=DEFAULT_MARKS)
    r.add_argument('--cpu'); r.add_argument('--hz', nargs='*'); r.add_argument('--log')
    a = p.parse_args(argv)
    if a.cmd == 'mark':
        add_mark(a.marks, a.step)
    elif a.cmd == 'sample':
        sample(a.out, a.seconds, a.every)
    else:
        report(a)
    return 0


if __name__ == '__main__':
    sys.exit(main())
