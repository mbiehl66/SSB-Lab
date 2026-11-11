"""After the order sweep: rank orders, then propose strength variants.

Pruning: skip the base setting, skip variants that fail the clean-speech check,
skip buckets the registry already covers.
"""
import csv, glob, itertools
from collections import defaultdict
from pathlib import Path
import numpy as np

LAB = Path(__file__).resolve().parent.parent.parent
R = LAB / 'work/gaussian_eval/ssb_disjoint_results' / 'cf3_screen'
import sys
sys.path.insert(0, str(LAB / 'experiments/ssb-speaker-disjoint'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import results_registry as reg
import plan_cf as P

BASE = dict(P.PRESETS['level4'])
GRID = {'spectral': (0.35, 0.65), 'mask': (0.15, 0.35), 'multi': (0.05, 0.20)}
SNRS = (-10.0, -5.0, 0.0)
NEED = 5


def bucket(rows, cond, snr, drop=1):
    per = {}
    for r in rows:
        if r['condition'] != cond or float(r['snr_db']) != snr:
            continue
        e = per.setdefault((r['clip_id'], r['noise_seed']), {'S': 0, 'D': 0, 'I': 0, 'n': 0})
        e['S'] += int(r['S']); e['D'] += int(r['D']); e['I'] += int(r['I'])
        e['n'] += int(r['reference_words'])
    if not per:
        return None
    s = sorted(per.items(), key=lambda kv: (kv[1]['S'] + kv[1]['D'] + kv[1]['I']) / max(kv[1]['n'], 1))
    kept = s[:max(len(s) - drop, 1)]
    S = sum(v['S'] for _, v in kept); D = sum(v['D'] for _, v in kept)
    I = sum(v['I'] for _, v in kept); n = sum(v['n'] for _, v in kept)
    return 100 * (S + D + I) / max(n, 1), 100 * (S + D + 2 * I) / max(n, 1), len(s)


def main():
    rows = []
    for p in glob.glob(str(R / '*.csv')):
        rows += list(csv.DictReader(open(p)))
    conds = sorted({r['condition'] for r in rows})
    print('order sweep (5 samples, worst dropped):')
    scores = defaultdict(dict)
    for c in conds:
        for snr in SNRS:
            b = bucket(rows, c, snr)
            if b:
                scores[c][snr] = b
    print(f"{'order':40s}" + ''.join(f'{s:+6.0f} dB' for s in SNRS) + '   mean')
    ranked = []
    for c in conds:
        vals = [scores[c][s][0] for s in SNRS if s in scores[c]]
        if not vals:
            continue
        ranked.append((np.mean(vals), c))
        order = c.split('order=')[1].split(',')[0]
        print(f'{order:40s}' + ''.join(f'{scores[c][s][0]:8.1f}' if s in scores[c] else '     n/a' for s in SNRS)
              + f'{np.mean(vals):8.1f}')
    ranked.sort()
    best_mean = ranked[0][1]
    best_order = best_mean.split('order=')[1].split(',')[0]
    print(f'\nbest mean order: {best_order}')

    registry = reg.build()
    print('\nstrength variants to run (one axis at a time, base = level4):')
    print(f"{'variant':44s}{'clean SI-SDR':>13}{'rms x':>7}  decision")
    for stage, values in GRID.items():
        for v in values:
            strengths = dict(BASE)
            strengths[stage] = v
            order = tuple(best_order.split('|'))
            spec = P.spec(order, strengths)
            si, rms = P.clean_check(order, strengths)
            if si < 0 or rms < 0.25:
                print(f'{stage}={v:<4} {str(strengths):30s}{si:12.1f}{rms:7.2f}  prune: clean damage')
                continue
            covered = [s for s in SNRS if reg.have(registry, spec, s, NEED)]
            todo = [s for s in SNRS if s not in covered]
            print(f'{stage}={v:<4} {str(strengths):30s}{si:12.1f}{rms:7.2f}  '
                  f'run {len(todo)} buckets' + (' (all covered)' if not todo else ''))


if __name__ == '__main__':
    main()
