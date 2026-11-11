#!/usr/bin/env python3
"""Weighted WRR scorer for SSB denoiser results.

WRR = (N - S - D)/N, DR = D/N. Weights follow the agreed operating profile:
-10 dB 5%, -5 dB 35%, 0 dB 35%, +5 dB 20%, +10 dB 5%.

Usage:
  score_wrr.py <results-dir-or-csv> [...] [--per-snr]

Only conditions measured at all five SNRs produce a weighted score; anything
else is reported as n/a so partial runs cannot masquerade as results.
"""
import argparse, csv, glob, sys
from pathlib import Path

WEIGHTS = {-10.0: 0.05, -5.0: 0.35, 0.0: 0.35, 5.0: 0.20, 10.0: 0.05}


def load(paths):
    rows = []
    for raw in paths:
        p = Path(raw)
        files = sorted(p.glob('*.csv')) if p.is_dir() else [p]
        for f in files:
            with open(f) as fh:
                rows += list(csv.DictReader(fh))
    return rows


def stats(rows, cond, snr, max_seed=None):
    S = D = N = 0
    for r in rows:
        if r['condition'] != cond or float(r['snr_db']) != snr:
            continue
        if max_seed is not None and int(r['noise_seed']) >= max_seed:
            continue
        S += int(r['S']); D += int(r['D']); N += int(r['reference_words'])
    if not N:
        return None
    return 100.0 * (N - S - D) / N, 100.0 * D / N


def weighted(rows, cond, per_snr=False, max_seed=None):
    vals = {s: stats(rows, cond, s, max_seed) for s in WEIGHTS}
    if per_snr:
        print(f'{cond}')
        for s, v in vals.items():
            print(f'   {s:+6.1f} dB  WRR {"n/a" if v is None else f"{v[0]:5.1f}"}  DR {"n/a" if v is None else f"{v[1]:4.1f}"}')
    if any(v is None for v in vals.values()):
        return None
    return sum(w * vals[s][0] for s, w in WEIGHTS.items())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('paths', nargs='+')
    ap.add_argument('--per-snr', action='store_true')
    ap.add_argument('--seeds', type=int, default=None, help='use only noise seeds < N')
    a = ap.parse_args()
    rows = load(a.paths)
    conds = sorted({r['condition'] for r in rows})
    scored = []
    for c in conds:
        w = weighted(rows, c, a.per_snr, a.seeds)
        scored.append((w if w is not None else -1.0, c, w))
    scored.sort(reverse=True)
    print(f'\n{"weighted WRR":>12}  condition')
    for _, c, w in scored:
        print(f'{("n/a" if w is None else f"{w:12.1f}")}  {c}')


if __name__ == '__main__':
    main()
