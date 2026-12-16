#!/usr/bin/env python3
"""E20 (D27) report: tables per family, breaking points and safety findings from the runs of e20_degrade.py.

    python3 scripts/e20_report.py --runs ~/clips/eval/e20/runs --text e20_report.txt [--plots plots/]

The plots (one per family, median detection, live and unknown share of the real segments) need
matplotlib; they show no images. A safety finding is an attack segment with an event at a level where its
base run has none. A family breaks at the first level where detection or live share falls below 90 % of the
base value on at least 3 of the 6 real segments.
"""
import argparse
import glob
import json
import os

import numpy as np

REAL = ['far_upright_P0', 'tilt_nolamp_glasses_P0', 'sweep_lossless', 'far_upright_2_P0', 'backlight_P0', 'accessories_P0']
ATT = ['spoof_screen_fullframe_P0', 'spoof_screen_close_P0', 'spoof_photo_P0', 'swap_photo_P0']
FAM = [('F1', 'low light and noise', ['dim1', 'dim2', 'dim3']), ('F4', 'H.264 stream', ['crf28', 'crf35', 'crf42']),
       ('F3', 'blur', ['blur1', 'blur2', 'blur3']), ('F2', 'gamma darkening', ['gamma1.6', 'gamma2.2', 'gamma3.0']),
       ('F5', 'low contrast', ['contrast0.7', 'contrast0.5', 'contrast0.3']),
       ('F8', 'overexposure', ['gain1.5', 'gain2.0', 'gain3.0']), ('F7', 'side light', ['ramp0.5', 'ramp0.3', 'ramp0.15']),
       ('F6', 'colour cast', ['warm', 'cool', 'strongwarm'])]
SHORT = {'far_upright_P0': 'far_upright', 'tilt_nolamp_glasses_P0': 'tilt_nolamp_gl', 'sweep_lossless': 'lossless',
         'far_upright_2_P0': 'far_upright_2', 'backlight_P0': 'backlight', 'accessories_P0': 'accessories',
         'spoof_screen_fullframe_P0': 'fullframe', 'spoof_screen_close_P0': 'screen_close', 'spoof_photo_P0': 'photo',
         'swap_photo_P0': 'swap_photo'}


def pct(v):
    return '-' if v is None else f'{100 * v:.0f}'


def fe(r):
    return '-' if r is None else '/'.join('none' if r.get(k) is None else f'{r[k]:.1f}' for k in ('first_3', 'first_10'))


def load(runs_dir):
    runs = [json.load(open(f)) for f in glob.glob(os.path.join(runs_dir, '*.json'))]
    return {(r['family'], r['level'], r['clip'], r['every']): r for r in runs}


def report(R):
    """The report text for the runs R, keyed by (family, level, clip, every)."""
    def base(clip, every=3):
        return R.get(('base', 'base', clip, every))

    out = []
    P = out.append
    P('E20 synthetic degradation sweep (D27). Every 3rd frame (10 fps). Real: detection % / live % / unknown % / first event at 3 and 10 fps (s).')
    P('Base rows:')
    for c in REAL:
        b = base(c)
        if b:
            P(f'  {SHORT[c]:15s} det {pct(b["detection"])} (stf {pct(b.get("detection_stf"))}) live {pct(b["live_share"])} '
              f'unknown {pct(b["unknown_share"])} first {fe(b)} | 2.7 {b["median_2.7"] or float("nan"):.3f} 4x {b["median_4x"] or float("nan"):.3f}')
    for c in ATT:
        b = base(c)
        if b:
            P(f'  {SHORT[c]:15s} det {pct(b["detection"])} live {pct(b["live_share"])} events 3/5/10 fps '
              f'{b.get("events_3")}/{b.get("events_5")}/{b.get("events_10")}')
    breaks, safety = {}, []
    for fam, title, levels in FAM:
        P(f'\n{fam} {title}')
        P('  level        | ' + ' | '.join(f'{SHORT[c]:>24s}' for c in REAL) + ' | real clips below 90 % of base')
        broke = None
        complete = True
        for lv in levels:
            cells, below = [], 0
            n = 0
            for c in REAL:
                r, b = R.get((fam, lv, c, 3)), base(c)
                if not r or not b:
                    cells.append(f'{"(pending)":>24s}')
                    continue
                n += 1
                dfail = r['detection'] < 0.9 * b['detection']
                lfail = (b['live_share'] is not None) and ((r['live_share'] or 0) < 0.9 * b['live_share'])
                below += dfail or lfail
                stf = f'({pct(r.get("detection_stf"))})' if r.get('detection_stf') is not None else ''
                cells.append(f'{pct(r["detection"]) + stf}/{pct(r["live_share"])}/{pct(r["unknown_share"])} {fe(r)}'.rjust(24))
            complete = complete and n == len(REAL)
            flag = n == len(REAL) and below >= 3
            if flag and broke is None:
                broke = lv
            P(f'  {lv:12s} | ' + ' | '.join(cells) + f' | {below} of {n}' + ('  BREAKS' if flag else ''))
        breaks[fam] = (levels.index(broke) + 1 if broke else (4 if complete else 5), broke if broke else (None if complete else 'pending'))
        arows = [(lv, c) for lv in levels for c in ATT if (fam, lv, c, 3) in R]
        if arows:
            P('  attacks, events 3/5/10 fps (base) and live %:')
            for lv in levels:
                parts = []
                for c in ATT:
                    r, b = R.get((fam, lv, c, 3)), base(c)
                    if not r or not b:
                        continue
                    e = f'{r["events_3"]}/{r["events_5"]}/{r["events_10"]}'
                    parts.append(f'{SHORT[c]} {e} live {pct(r["live_share"])} (base {pct(b["live_share"])})')
                    for k in ('events_3', 'events_5', 'events_10'):
                        if r[k] > 0 and b[k] == 0:
                            safety.append(f'{fam} {lv} {c}: {k} {r[k]} where the base run has 0')
                    f1 = R.get((fam, lv, c, 1))
                    if f1:
                        b1 = base(c, 1)
                        parts[-1] += (f' | every frame: 3/10/15/all fps {f1["events_3"]}/{f1["events_10"]}/{f1["events_15"]}/{f1["events_0"]}'
                                      + (f' (base {b1["events_3"]}/{b1["events_10"]}/{b1["events_15"]}/{b1["events_0"]})' if b1 else ''))
                        for k in ('events_3', 'events_10', 'events_15', 'events_0'):
                            if f1[k] > 0 and (b1 is None or b1[k] == 0):
                                safety.append(f'{fam} {lv} {c} (every frame): {k} {f1[k]} where the base run has 0')
                P(f'    {lv:12s} ' + '; '.join(parts))
    P('\nBreaking point (first level with detection or live share below 90 % of base on at least 3 of 6 real clips):')
    for fam, title, levels in sorted(FAM, key=lambda f: breaks[f[0]][0]):
        lvl, name = breaks[fam]
        P(f'  {fam} {title:22s} ' + ('not finished' if name == 'pending' else f'breaks at level {lvl} ({name})' if name else 'does not break within the levels tested'))
    P('\nSafety findings: ' + ('NONE' if not safety else ''))
    for s in safety:
        P('  ' + s)
    return '\n'.join(out)


def plot(R, folder):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    os.makedirs(folder, exist_ok=True)
    for fam, title, levels in FAM:
        fig, ax = plt.subplots(figsize=(6, 3.6))
        x = list(range(len(levels) + 1))
        for key, lab, colour in (('detection', 'detection', '#1f77b4'), ('live_share', 'live share', '#2ca02c'),
                                 ('unknown_share', 'unknown share', '#d62728')):
            ys = []
            for lv in ['base'] + levels:
                vals = [R[('base' if lv == 'base' else fam, lv, c, 3)][key] for c in REAL
                        if ('base' if lv == 'base' else fam, lv, c, 3) in R and R[('base' if lv == 'base' else fam, lv, c, 3)][key] is not None]
                ys.append(100 * np.median(vals) if vals else np.nan)
            ax.plot(x, ys, marker='o', label=lab + ' (median of 6 real clips)', color=colour)
        ax.set_xticks(x, ['base'] + levels)
        ax.set_ylim(-3, 103)
        ax.set_ylabel('%')
        ax.set_title(f'E20 {fam}: {title} (synthetic, one person)')
        ax.legend(fontsize=7, loc='center left')
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(f'{folder}/e20_{fam}.png', dpi=110)
        plt.close(fig)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--runs', required=True, help='the runs/ folder of e20_degrade.py')
    p.add_argument('--text', help='also write the report to this file')
    p.add_argument('--plots', help='write one PNG per family into this folder (needs matplotlib)')
    a = p.parse_args(argv)
    R = load(a.runs)
    txt = report(R)
    print(txt)
    if a.text:
        open(a.text, 'w').write(txt + '\n')
    if a.plots:
        plot(R, a.plots)


if __name__ == '__main__':
    main()
