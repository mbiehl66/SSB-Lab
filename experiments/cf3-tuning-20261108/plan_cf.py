"""Plan the 3-stage conventional-chain sweep.

Pruning rules (so pointless work is not executed):
  1. A stage with strength 0 is a no-op: such a combination is represented by
     its shorter equivalent order and skipped as a duplicate.
  2. A combination that damages clean speech beyond a threshold (SI-SDR < 0 dB
     or output RMS < 25 % of input on a clean clip) is rejected before any ASR
     is spent on it.
  3. A bucket (condition, SNR) that the results registry already holds with at
     least the required sample count is skipped.

Usage: python plan_cf.py [--need 5] [--preset level4]
"""
import argparse, itertools, sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(LAB / 'experiments/ssb-speaker-disjoint'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import results_registry as reg
import cf3
import numpy as np
import run_eval as re_

PRESETS = {
    'level4': {'spectral': 0.50, 'mask': 0.25, 'multi': 0.10},
    'level6': {'spectral': 0.58, 'mask': 0.34, 'multi': 0.10},
}
SNRS = (-10.0, -5.0, 0.0)
CLIPS = ['test_121_121726_0000', 'test_1221_135767_0001', 'test_1284_134647_0000',
         'test_1995_1837_0000', 'test_2830_3980_0000']


def clean_check(order, strengths, clip='test_3570_5695_0001', seconds=8.0):
    x = re_.load_clip_from_zip(clip)[: int(8000 * seconds)].astype(np.float64)
    y = cf3.process(x, order=order, strengths=strengths).astype(np.float64)
    n = min(len(x), len(y))
    r, e = x[:n], y[:n]
    s = np.dot(e, r) / max(np.dot(r, r), 1e-20)
    t = s * r
    si = 10 * np.log10(np.sum(t ** 2) / max(np.sum((e - t) ** 2), 1e-20))
    rms = np.sqrt(np.mean(e ** 2)) / max(np.sqrt(np.mean(r ** 2)), 1e-20)
    return si, rms


def spec(order, strengths):
    s = ','.join(f's_{k}={strengths[k]}' for k in ('spectral', 'mask', 'multi'))
    return f"cf3:order={'|'.join(order)},{s}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--need', type=int, default=5)
    ap.add_argument('--preset', default='level4')
    a = ap.parse_args()

    strengths = PRESETS[a.preset]
    registry = reg.build()
    rows = []
    for order in itertools.permutations(('spectral', 'mask', 'multi')):
        if any(strengths[s] <= 0 for s in order):
            rows.append((order, 'pruned: zero-strength stage', None, None))
            continue
        si, rms = clean_check(order, strengths)
        if si < 0 or rms < 0.25:
            rows.append((order, f'pruned: clean-speech damage (SI-SDR {si:.1f} dB, rms x{rms:.2f})', si, rms))
            continue
        covered = [s for s in SNRS if reg.have(registry, spec(order, strengths), s, a.need)]
        note = f'runs {len(SNRS) - len(covered)} buckets' if len(covered) < len(SNRS) else 'skip: all buckets in registry'
        rows.append((order, note, si, rms))

    print(f'preset {a.preset} {strengths}  need={a.need} samples/bucket  clips={len(CLIPS)}')
    print(f"{'order':34s}{'clean SI-SDR':>13}{'rms x':>7}  decision")
    for order, note, si, rms in rows:
        label = ' > '.join(order)
        if si is None:
            print(f'{label:34s}{"-":>13}{"-":>7}  {note}')
        else:
            print(f'{label:34s}{si:12.1f}{rms:7.2f}  {note}')


if __name__ == '__main__':
    main()
