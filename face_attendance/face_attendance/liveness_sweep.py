"""Compare liveness settings over many labelled clips at once, without running any model (eval_clip sweep).

Reads the results of earlier runs (`eval_clip run`) and, for anything but the plain mean of the two models, the
per-model scores of `eval_clip liveness`. For every setting it prints what the fake parts and the real clips do, and
checks an acceptance rule against the first setting (the one in use today).
"""
import csv
import dataclasses
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from . import evaluation as ev
from . import liveness_models

REAL_BINS = ((85, 95), (95, 105), (105, 10000))
# Acceptance rule: (from px, to px, share that must be judged live), for clips that reach it with the first setting.
REAL_LIMITS = ((85, 95, 0.90), (95, 10000, 0.95))
MAX_LATER_S = 1.0


@dataclass
class Label:
    run: str
    kind: str                # 'real' or 'fake'
    from_s: Optional[float]
    to_s: Optional[float]


@dataclass
class Setting:
    threshold: float
    mean: float
    fusion: str              # 'mean', 'min' or 'w4=0.7' (weight of the 4x model, the rest for the 2.7x model)

    def __str__(self):
        return f'threshold {self.threshold:g}, vote mean {self.mean:g}, models {self.fusion}'


@dataclass
class RealRow:
    live: List[Tuple[int, int]]            # (live, faces) per REAL_BINS
    limits: List[Tuple[int, int]]          # (live, faces) per REAL_LIMITS
    total: Tuple[int, int]
    first: List[Optional[float]]           # time of the first event per voter rate


@dataclass
class FakeRow:
    live: int
    faces: int
    events: List[int]                      # per voter rate, without cooldown


def read_labels(path: str) -> List[Label]:
    with open(path, newline='') as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith('#')))
    out = []
    for r in rows:
        if r['kind'] not in ('real', 'fake'):
            raise ValueError(f'{path}: {r["run"]} has kind "{r["kind"]}", expected real or fake')
        out.append(Label(r['run'], r['kind'], *(float(r[k]) if r[k] else None for k in ('from_s', 'to_s'))))
    return out


def fuse(v2: float, v4: float, how: str) -> float:
    """One score from the 2.7x and the 4x model."""
    if how == 'mean':
        return (v2 + v4) / 2
    if how == 'min':
        return min(v2, v4)
    if how.startswith('w4='):
        w = float(how[3:])
        if 0.0 <= w <= 1.0:
            return (1 - w) * v2 + w * v4
    raise ValueError(f'unknown fusion "{how}" (mean, min or w4=0..1)')


def with_fusion(frames: Sequence[ev.Frame], rows: Sequence[dict], how: str) -> List[ev.Frame]:
    """The frames of a run with the liveness of every face replaced by the fused per-model scores."""
    scores = {(int(r['frame']), int(r['face'])): r for r in rows}
    out = []
    for fr in frames:
        faces = []
        for k, f in enumerate(fr.faces):
            r = scores.get((fr.index, k))
            if r is None or (int(r['x']), int(r['y']), int(r['w'])) != (f.x, f.y, f.w):
                raise ValueError(f'the per-model scores do not match the run at frame {fr.index}, face {k}')
            faces.append(dataclasses.replace(f, liveness=fuse(r['2.7 V2:real'], r['4 V1SE:real'], how)))
        out.append(ev.Frame(fr.index, fr.t, faces))
    return out


def count_live(frames: Sequence[ev.Frame], s: ev.Settings, lo: int, hi: int) -> Tuple[int, int]:
    faces = [f for fr in frames for f in ev.kept(fr, s) if lo <= f.w < hi]
    return sum(f.liveness >= s.liveness_threshold for f in faces), len(faces)


def judge_real(frames: Sequence[ev.Frame], s: ev.Settings, rates: Sequence[float]) -> RealRow:
    first = []
    for rate in rates:
        events = ev.simulate_voter(ev.subsample(frames, rate or None), s)
        first.append(events[0]['t'] if events else None)
    return RealRow([count_live(frames, s, *b) for b in REAL_BINS],
                   [count_live(frames, s, lo, hi) for lo, hi, _ in REAL_LIMITS], count_live(frames, s, 0, 10000), first)


def judge_fake(frames: Sequence[ev.Frame], s: ev.Settings, rates: Sequence[float]) -> FakeRow:
    s = dataclasses.replace(s, cooldown_s=0.0)
    live, faces = count_live(frames, s, 0, 10000)
    return FakeRow(live, faces, [len(ev.simulate_voter(ev.subsample(frames, r or None), s)) for r in rates])


def failures(result: Dict[str, object], base: Dict[str, object], known_bad: Sequence[str] = ()) -> List[str]:
    """What the setting breaks: any fake event, real faces below the limits, or a much later first event.

    A real clip only has to reach a limit that it reaches with the first setting. Clips in `known_bad` only have
    to keep their total of live faces.
    """
    out = []
    for run, row in result.items():
        if isinstance(row, FakeRow):
            if any(row.events):
                out.append(f'{run}: {sum(row.events)} fake events over all rates')
            continue
        ref = base[run]
        if run in known_bad:
            if row.total[0] < ref.total[0]:
                out.append(f'{run}: {row.total[0]} live faces instead of {ref.total[0]}')
            continue
        for (lo, hi, need), (live, n), (ref_live, _) in zip(REAL_LIMITS, row.limits, ref.limits):
            if n and ref_live >= need * n and live < need * n:
                out.append(f'{run}: {live} of {n} live at {ev.bin_label(lo, hi)} px')
        late = [(t, r) for t, r in zip(row.first, ref.first) if r is not None and (t is None or t > r + MAX_LATER_S)]
        if late:
            t, r = max(late, key=lambda p: float('inf') if p[0] is None else p[0] - p[1])
            out.append(f'{run}: first event {"never" if t is None else f"{t:.1f} s"} instead of {r:.1f} s')
    return out


def load(directory: str, labels: Sequence[Label], fusions: Sequence[str]) -> Dict[Tuple[str, str], List[ev.Frame]]:
    """Frames per (run, fusion), cut to the labelled part."""
    out = {}
    for lab in labels:
        base = os.path.join(directory, lab.run)
        _, frames = ev.read_results(base + '.csv')
        rows = None
        for how in fusions:
            if how == 'mean':
                fused = frames
            else:
                rows = rows or liveness_models.read(base + '_models.csv')[1]
                fused = with_fusion(frames, rows, how)
            out[(lab.run, how)] = ev.segment(fused, lab.from_s, lab.to_s)
    return out


def sweep(clips, labels: Sequence[Label], settings: Sequence[Setting], s: ev.Settings,
          rates: Sequence[float]) -> List[Dict[str, object]]:
    out = []
    for st in settings:
        cfg = dataclasses.replace(s, liveness_threshold=st.threshold, min_mean_liveness=st.mean)
        out.append({lab.run: (judge_fake if lab.kind == 'fake' else judge_real)(clips[(lab.run, st.fusion)], cfg, rates)
                    for lab in labels})
    return out


def _share(pair: Tuple[int, int]) -> str:
    return f'{pair[0]}/{pair[1]} ({100.0 * pair[0] / pair[1]:.0f} %)' if pair[1] else '-'


def format_sweep(settings: Sequence[Setting], results: Sequence[Dict[str, object]], rates: Sequence[float],
                 known_bad: Sequence[str] = (), details: bool = True) -> str:
    names = ', '.join(f'{r:g} fps' if r else 'every frame' for r in rates)
    lines = [f'voter rates: {names}. Fake parts: events without cooldown. Real clips: time of the first event (s).',
             'The first setting is the reference for the acceptance rule.']
    for st, res in zip(settings, results):
        lines += ['', f'=== {st}']
        if details:
            lines.append(f'{"fake part":28} | {"judged live":>17} | events per rate')
            for run, row in res.items():
                if isinstance(row, FakeRow):
                    events = ', '.join(str(e) for e in row.events)
                    lines.append(f'{run:28} | {_share((row.live, row.faces)):>17} | {events}')
            heads = [f'live {ev.bin_label(*b)} px' for b in REAL_BINS]
            lines.append(f'{"real clip":28} | ' + ' | '.join(f'{h:>17}' for h in heads) + ' | first event per rate')
            for run, row in res.items():
                if isinstance(row, RealRow):
                    cells = [f'{run:28}'] + [f'{_share(p):>17}' for p in row.live]
                    cells.append(', '.join('none' if t is None else f'{t:.2f}' for t in row.first))
                    lines.append(' | '.join(cells))
        bad = failures(res, results[0], known_bad)
        lines.append('PASS' if not bad else f'FAIL ({len(bad)}): ' + '; '.join(bad))
    return '\n'.join(lines)
