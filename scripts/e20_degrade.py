#!/usr/bin/env python3
"""E20 (D27): synthetic degradation sweep over recorded clips. Offline, CPU only, resumable.

Good recordings are degraded in memory, level by level, and fed through the evaluation path of
`eval_clip run` (shipped `small` detector at evaluation confidence 0.3, encoder, enrolled faces and both
liveness models). One `<run>.json` with the metrics is written per finished run, so a stopped sweep picks
up where it stopped. Create `<out>/STOP` to stop before the next run.

Run it inside the dev container (it needs the package and the models), for example:

    python3 -u scripts/e20_degrade.py --clips /clips --faces /faces --out /out main

F4 (H.264) reads re-encoded segments from `<clips>/eval/e20/f4/<clip>_crf<N>.mkv`. They are made on the
host (the image has no ffmpeg), one per clip and level, with the segment start and length of SEGMENTS:

    ffmpeg -v error -ss 0 -i far_upright_P0.mkv -t 20 -an -c:v libx264 -preset veryfast -crf 28 -r 30 \
        -pix_fmt yuv420p far_upright_P0_crf28.mkv

`degrade` is pure numpy/OpenCV and is covered by `face_attendance/test/test_e20_degrade.py`.
"""
import argparse
import json
import os
import sys
import time

import cv2
import numpy as np

# (clip, start s, length s): the same segment for every level
REAL = [('far_upright_P0', 0, 20), ('tilt_nolamp_glasses_P0', 0, 20), ('sweep_lossless', 0, 20),
        ('far_upright_2_P0', 0, 20), ('backlight_P0', 0, 20), ('accessories_P0', 0, 20)]
ATT = [('spoof_screen_fullframe_P0', 4, 20), ('spoof_screen_close_P0', 8, 20), ('spoof_photo_P0', 8, 20),
       ('swap_photo_P0', 15, 16)]
FAMILIES = [  # name, levels, attacks too, small_then_full detection rate too; in the order they were run
    ('F1', ['dim1', 'dim2', 'dim3'], True, True),
    ('F4', ['crf28', 'crf35', 'crf42'], True, False),
    ('F3', ['blur1', 'blur2', 'blur3'], True, False),
    ('F2', ['gamma1.6', 'gamma2.2', 'gamma3.0'], True, True),
    ('F5', ['contrast0.7', 'contrast0.5', 'contrast0.3'], True, False),
    ('F8', ['gain1.5', 'gain2.0', 'gain3.0'], False, False),
    ('F7', ['ramp0.5', 'ramp0.3', 'ramp0.15'], False, True),
    ('F6', ['warm', 'cool', 'strongwarm'], False, False),
]
EVERY = 3     # every third frame of the 30 fps clips (10 fps); attack follow-ups use every frame
DIM = {'dim1': (0.5, 3), 'dim2': (0.3, 6), 'dim3': (0.15, 10)}            # scale, noise sigma per channel
CAST = {'warm': (1.3, 0.7), 'cool': (0.7, 1.3), 'strongwarm': (1.5, 0.5)}  # red and blue factors


def degrade(level: str, bgr: np.ndarray, idx: int) -> np.ndarray:
    """The frame `bgr` (uint8, BGR) at degradation `level`. `idx` seeds the noise of the dim levels.

    'base' and the crf levels return the frame unchanged (crf frames come from re-encoded files).
    """
    f = bgr.astype(np.float32)
    if level == 'base' or level.startswith('crf'):
        return bgr
    if level.startswith('dim'):
        scale, sigma = DIM[level]
        rng = np.random.default_rng(idx)
        f = f * scale + rng.normal(0, sigma, f.shape)
    elif level.startswith('gamma'):
        f = 255.0 * (f / 255.0) ** float(level[5:])
    elif level.startswith('blur'):
        return cv2.GaussianBlur(bgr, (0, 0), float(level[4:]))
    elif level.startswith('contrast'):
        m = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).mean()
        f = m + float(level[8:]) * (f - m)
    elif level.startswith('gain'):
        f = f * float(level[4:])
    elif level.startswith('ramp'):
        k = float(level[4:])
        f = f * np.linspace(1.0, k, f.shape[1], dtype=np.float32)[None, :, None]
    elif level in CAST:
        r, b = CAST[level]
        f[:, :, 2] *= r
        f[:, :, 0] *= b
    else:
        raise ValueError(f'unknown level {level!r}')
    return np.clip(np.rint(f), 0, 255).astype(np.uint8)


def noise_sigma(grey: np.ndarray) -> float:
    """Noise standard deviation of a grey image (Immerkaer 1996, fast noise variance estimation)."""
    k = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float64)
    h, w = grey.shape
    if h < 3 or w < 3:
        return float('nan')
    conv = cv2.filter2D(grey.astype(np.float64), -1, k)[1:-1, 1:-1]
    return float(np.sqrt(np.pi / 2) * np.abs(conv).sum() / (6 * (w - 2) * (h - 2)))


# ---------------------------------------------------------------- the sweep (needs the package and models)

class Sweep:
    def __init__(self, clips, faces, out):
        from face_attendance import evaluation as ev
        from face_attendance.eval_clip import _commit, _detector
        from face_attendance.liveness import LivenessClassifier
        from face_attendance.recognizer import FaceDatabase, FaceEncoder
        self.ev, self.clips, self.out = ev, clips, out
        os.makedirs(out + '/runs', exist_ok=True)
        os.makedirs(out + '/csv', exist_ok=True)
        share = os.path.join(os.path.dirname(os.path.realpath(sys.modules['face_attendance'].__file__)), '..')
        self.db = FaceDatabase(faces)
        self.enc = FaceEncoder()
        self.clf = _Proxy(LivenessClassifier(os.path.join(share, 'models/anti_spoof'), 'cpu'))
        self.det = _detector(0.3, 40, 'small', 0.6)
        self.stf = _detector(0.6, 40, 'small_then_full', 0.6)
        self.commit = _commit()

    def frames(self, clip, t0, dur, level, every=EVERY):
        ev = self.ev
        if level.startswith('crf'):
            for i, t, bgr in ev.iter_frames(f'{self.clips}/eval/e20/f4/{clip}_{level}.mkv'):
                if i % every == 0:
                    yield i, t, bgr
            return
        first, n = int(round(t0 * 30)), int(round(dur * 30))
        for i, t, bgr in ev.iter_frames(f'{self.clips}/{clip}.mkv'):
            if i < first:
                continue
            k = i - first
            if k >= n:
                break
            if k % every == 0:
                yield k, k / 30.0, degrade(level, bgr, i)

    def metrics(self, csv_path, kind, rates):
        ev = self.ev
        _, frs = ev.read_results(csv_path)
        n = len(frs)
        det = sum(1 for fr in frs if any(f.det_score >= 0.6 for f in fr.faces))
        faces = [f for fr in frs for f in fr.faces if f.det_score >= 0.6]
        big = [f for f in faces if f.w >= 85]
        out = {'frames': n, 'detection': det / n if n else float('nan'),
               'faces': len(faces), 'faces85': len(big),
               'live_share': (sum(f.liveness >= 0.5 for f in big) / len(big)) if big else None,
               'unknown_share': (sum(not (f.nearest != 'unknown' and 0 <= f.match_distance <= 0.6) for f in faces)
                                 / len(faces)) if faces else None}
        t0 = frs[0].t if frs else 0.0
        if kind == 'real':
            st = ev.Settings(cooldown_s=300.0)
            for r in rates:
                evs = [e for e in ev.simulate_voter(ev.subsample(frs, r), st) if e['identity'] != 'unknown']
                out[f'first_{r:g}'] = round(evs[0]['t'] - t0, 2) if evs else None
        else:
            st = ev.Settings(cooldown_s=0.0)
            for r in rates:
                evs = [e for e in ev.simulate_voter(ev.subsample(frs, r or None), st) if e['identity'] != 'unknown']
                out[f'events_{r:g}'] = len(evs)
        return out

    def run_one(self, family, level, kind, clip, t0, dur, stf, every=EVERY):
        ev, out = self.ev, self.out
        tag = f'{family}_{level}__{clip}' + ('' if every == EVERY else f'__every{every}')
        done = f'{out}/runs/{tag}.json'
        if os.path.exists(done):
            return json.load(open(done))
        if os.path.exists(f'{out}/STOP'):
            sys.exit('STOP file present: stopping before ' + tag)
        csv_path, timing = f'{out}/csv/{tag}.csv', f'{out}/csv/{tag}_timing.csv'
        evaluator = _Evaluator(self.det, self.enc, self.db, self.clf)
        header = {'input': f'{self.clips}/{clip}.mkv {t0}+{dur} s, degradation {level}', 'every': str(every),
                  'commit': self.commit, 'eval_confidence': '0.3', 'min_face_size': '40',
                  'detector_input': 'small', 'enrolled': f'{", ".join(self.db.names)}'}
        start = time.time()
        ev.run(self.frames(clip, t0, dur, level, every), evaluator, csv_path, timing, header)
        rates = [3.0, 10.0] if kind == 'real' else ([3.0, 5.0, 10.0] if every == EVERY else [3.0, 10.0, 15.0, 0.0])
        m = self.metrics(csv_path, kind, rates)
        mods = [(a, b) for d, w, a, b in evaluator.models if d >= 0.6 and w >= 85]
        m['median_2.7'] = float(np.median([a for a, _ in mods])) if mods else None
        m['median_4x'] = float(np.median([b for _, b in mods])) if mods else None
        if stf:
            n = hit = 0
            for _, _, bgr in self.frames(clip, t0, dur, level, every):
                n += 1
                hit += bool(self.stf.detect(bgr))
            m['detection_stf'] = hit / n if n else None
        m.update({'family': family, 'level': level, 'kind': kind, 'clip': clip, 'every': every,
                  'secs': round(time.time() - start, 1)})
        json.dump(m, open(done + '.part', 'w'))
        os.replace(done + '.part', done)
        print(json.dumps(m), flush=True)
        return m

    def crop_stats(self, clip, t0, dur, level, boxes_csv):
        ev = self.ev
        _, frs = ev.read_results(boxes_csv)
        by = {fr.index: [f for f in fr.faces if f.det_score >= 0.6] for fr in frs}
        lum, noi = [], []
        src = self.frames(clip, t0, dur, level) if level != 'real' else \
            ev.iter_frames(f'{self.clips}/{clip}.mkv', every=EVERY)
        for i, _, bgr in src:
            for f in by.get(i, []):
                g = cv2.cvtColor(bgr[max(0, f.y):f.y + f.h, max(0, f.x):f.x + f.w], cv2.COLOR_BGR2GRAY)
                if g.size:
                    lum.append(g.mean())
                    noi.append(noise_sigma(g))
        q = lambda v, p: float(np.percentile(v, p)) if v else None  # noqa: E731
        return {'crop_grey_median': q(lum, 50), 'crop_grey_iqr': [q(lum, 25), q(lum, 75)], 'noise_median': q(noi, 50)}

    def c0(self):
        """Calibration: the real dim recording (stored shipped run) against F1 on far_upright_P0."""
        ev, out = self.ev, self.out
        path = f'{out}/c0.json'
        if os.path.exists(path):
            return
        res = {}
        _, frs = ev.read_results(f'{self.clips}/eval/dim.csv')
        frs = [fr for fr in frs if fr.index % EVERY == 0]
        det = sum(1 for fr in frs if any(f.det_score >= 0.6 for f in fr.faces)) / len(frs)
        big = [f for fr in frs for f in fr.faces if f.det_score >= 0.6 and f.w >= 85]
        r = {'detection': det, 'live_share': sum(f.liveness >= 0.5 for f in big) / len(big), 'faces85': len(big)}
        r.update(self.crop_stats('sweep_dim', 0, 60, 'real', f'{self.clips}/eval/dim.csv'))
        res['sweep_dim (real, shipped run)'] = r
        for level in ['base', 'dim1', 'dim2', 'dim3']:
            fam = 'F1' if level != 'base' else 'base'
            m = dict(self.run_one(fam, level, 'real', 'far_upright_P0', 0, 20, True))
            m.update(self.crop_stats('far_upright_P0', 0, 20, level, f'{out}/csv/{fam}_{level}__far_upright_P0.csv'))
            res[f'far_upright_P0 {level}'] = m
        json.dump(res, open(path, 'w'), indent=1)
        print('C0', json.dumps(res, indent=1), flush=True)

    def main(self):
        self.c0()
        for clip, t0, dur in REAL + ATT:   # base rows
            self.run_one('base', 'base', 'real' if (clip, t0, dur) in REAL else 'att', clip, t0, dur, True)
        for fam, levels, attacks, stf in FAMILIES:
            print(f'FAMILY START {fam}: load {os.getloadavg()}', flush=True)
            for level in levels:
                for clip, t0, dur in REAL:
                    self.run_one(fam, level, 'real', clip, t0, dur, stf)
                if not attacks:
                    continue
                for clip, t0, dur in ATT:
                    m = self.run_one(fam, level, 'att', clip, t0, dur, stf)
                    b = json.load(open(f'{self.out}/runs/base_base__{clip}.json'))
                    if needs_follow_up(m, b):
                        print(f'FOLLOW-UP {fam} {level} {clip}', flush=True)
                        self.run_one(fam, level, 'att', clip, t0, dur, False, every=1)
                        self.run_one('base', 'base', 'att', clip, t0, dur, False, every=1)
            print(f'FAMILY DONE {fam}', flush=True)
        print('ALL DONE', flush=True)


def needs_follow_up(m: dict, base: dict) -> bool:
    """An attack run is repeated on every frame if its events rise or its live share rises over 5 points."""
    rise = any(m[k] > base[k] for k in m if k.startswith('events_'))
    return rise or (m['live_share'] or 0) > (base['live_share'] or 0) + 0.05


class _Proxy:
    """The liveness classifier, keeping the per-model probabilities of the last call (same numbers as score)."""

    def __init__(self, inner):
        self.inner, self.last = inner, None

    def score(self, bgr, boxes):
        if not boxes:
            self.last = None
            return []
        p = self.inner.score_models(bgr, boxes)
        self.last = p
        return (p.sum(axis=0)[:, 1] / len(self.inner.models)).tolist()


def _Evaluator(*a):
    from face_attendance import evaluation as ev

    class Evaluator(ev.FrameEvaluator):
        def __init__(self, *args):
            super().__init__(*args)
            self.models = []  # per face: (det_score, width, p_real model 0, p_real model 1)

        def evaluate(self, bgr):
            faces, tm = super().evaluate(bgr)
            if self.classifier.last is not None:
                for k, f in enumerate(faces):
                    self.models.append((f['det_score'], f['w'], self.classifier.last[0, k, 1],
                                        self.classifier.last[1, k, 1]))
            return faces, tm
    return Evaluator(*a)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--clips', required=True, help='folder with the clips (<clip>.mkv) and eval/dim.csv')
    p.add_argument('--faces', required=True, help='enrolled faces folder (read only)')
    p.add_argument('--out', required=True, help='output folder (runs/, csv/, c0.json)')
    p.add_argument('step', choices=['c0', 'main'], nargs='?', default='main')
    a = p.parse_args(argv)
    if os.path.exists(f'{a.out}/STOP'):
        sys.exit('STOP file present')
    sweep = Sweep(a.clips, a.faces, a.out)
    getattr(sweep, a.step)()


if __name__ == '__main__':
    main()
