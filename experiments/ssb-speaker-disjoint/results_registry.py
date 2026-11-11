"""Registry of measured buckets, so sweeps never re-run what already exists.

A bucket is (condition, snr_db). For each it stores the number of samples and the
trimmed pooled WER (worst sample dropped), plain and insertion-weighted.

Usage:
    python results_registry.py            # rebuild and print a summary
"""
import csv, glob, json
from collections import defaultdict
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
R = LAB / 'work/gaussian_eval/ssb_disjoint_results'
OUT = Path(__file__).resolve().parent / 'results_registry.json'


def _rows():
    rows = []
    for d in sorted(p for p in R.iterdir() if p.is_dir()):
        for f in d.glob('*.csv'):
            for r in csv.DictReader(open(f)):
                rows.append(r)
    return rows


def build(drop=1):
    rows = _rows()
    buckets = defaultdict(dict)
    for r in rows:
        try:
            snr = float(r['snr_db'])
            S, D, I = int(r['S']), int(r['D']), int(r['I'])
            n = int(r['reference_words'])
        except (KeyError, ValueError):
            continue
        e = buckets[(r['condition'], snr)].setdefault(
            (r['clip_id'], r['noise_seed']),
            {'S': 0, 'D': 0, 'I': 0, 'n': 0})
        e['S'] += S; e['D'] += D; e['I'] += I; e['n'] += n

    reg = {}
    for (cond, snr), per in buckets.items():
        samples = sorted(per.items(),
                         key=lambda kv: (kv[1]['S'] + kv[1]['D'] + kv[1]['I']) / max(kv[1]['n'], 1))
        kept = samples[:max(len(samples) - drop, 1)]
        S = sum(v['S'] for _, v in kept); D = sum(v['D'] for _, v in kept)
        I = sum(v['I'] for _, v in kept); n = sum(v['n'] for _, v in kept)
        reg[f'{cond}|{snr:+.1f}'] = {
            'condition': cond, 'snr_db': snr, 'samples': len(samples), 'kept': len(kept),
            'words': n,
            'wer': round(100 * (S + D + I) / max(n, 1), 2),
            'wer_i2': round(100 * (S + D + 2 * I) / max(n, 1), 2),
        }
    return reg


def have(reg, condition, snr, need):
    e = reg.get(f'{condition}|{snr:+.1f}')
    return bool(e) and e['samples'] >= need


def main():
    reg = build()
    OUT.write_text(json.dumps(reg, indent=1, sort_keys=True))
    print(f'{len(reg)} buckets -> {OUT}')
    by_cond = defaultdict(list)
    for k, v in reg.items():
        by_cond[v['condition']].append(v)
    for c, items in sorted(by_cond.items(), key=lambda kv: -len(kv[1]))[:20]:
        snrs = ','.join(f"{i['snr_db']:+.0f}" for i in sorted(items, key=lambda x: x['snr_db']))
        print(f"  {c[:58]:58s} {len(items):2d} SNRs [{snrs}]")


if __name__ == '__main__':
    main()
