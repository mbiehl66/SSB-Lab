"""Wet/dry blend curve across the full SNR grid.

0 and -5 dB come from the 4-seed sweep (8 samples per bucket); the other SNRs
come from the 3-seed extension (6 samples per bucket). Every bucket drops its
single worst sample before pooling, as requested.
"""
import csv, glob
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
R = LAB / 'work/gaussian_eval/ssb_disjoint_results'
OUT = Path(__file__).resolve().parent / 'WET_CURVE.md'


def load(dirs):
    rows = []
    for d in dirs:
        for p in glob.glob(str(R / d / '*.csv')):
            rows += list(csv.DictReader(open(p)))
    return rows


def bucket(rows, cond, snr, drop=1):
    per = {}
    for r in rows:
        if r['condition'] != cond or float(r['snr_db']) != snr:
            continue
        e = per.setdefault((r['clip_id'], r['noise_seed']), {'S': 0., 'D': 0., 'I': 0., 'n': 0.})
        e['S'] += int(r['S']); e['D'] += int(r['D']); e['I'] += int(r['I'])
        e['n'] += int(r['reference_words'])
    if not per:
        return None
    s = sorted(per.items(), key=lambda kv: (kv[1]['S'] + kv[1]['D'] + kv[1]['I']) / max(kv[1]['n'], 1))
    kept = s[:max(len(s) - drop, 1)]
    S = sum(v['S'] for _, v in kept); D = sum(v['D'] for _, v in kept)
    I = sum(v['I'] for _, v in kept); n = sum(v['n'] for _, v in kept)
    return {'S': 100 * S / n, 'D': 100 * D / n, 'I': 100 * I / n,
            'wer': 100 * (S + D + I) / n, 'w2': 100 * (S + D + 2 * I) / n,
            'samples': len(s), 'kept': len(kept)}


def main():
    rows = load(['dpdf_wet', 'dpdf_wet_ext'])
    conds = sorted({r['condition'] for r in rows}, key=lambda c: float(c.split('=')[-1]))
    snrs = sorted({float(r['snr_db']) for r in rows})
    lines = ['# DPDFNet-8 wet/dry curve, all SNRs', '',
             'Beam=2, locked speakers 3570/4077. 0 and -5 dB: 8 samples per bucket;',
             'other SNRs: 6 samples. One worst sample dropped per bucket.', '']

    for key, title in (('wer', 'Plain WER'), ('w2', 'Insertion-weighted WER (I x2)')):
        lines += [f'## {title}', '', '| wet | ' + ' | '.join(f'{s:+.1f}' for s in snrs) + ' |',
                  '|---|' + '---|' * len(snrs)]
        for c in conds:
            wet = c.split('=')[-1]
            cells = []
            for s in snrs:
                t = bucket(rows, c, s)
                cells.append(f'{t[key]:.1f}' if t else '–')
            lines.append(f'| {wet} | ' + ' | '.join(cells) + ' |')
        lines.append('')

    lines += ['## Error composition (S / D / I per 100 words)', '',
              '| wet | SNR | S | D | I | samples |', '|---|---|---|---|---|---|']
    for c in conds:
        wet = c.split('=')[-1]
        for s in snrs:
            t = bucket(rows, c, s)
            if t:
                lines.append(f"| {wet} | {s:+.1f} | {t['S']:.1f} | {t['D']:.1f} | "
                             f"{t['I']:.1f} | {t['samples']} |")
    lines.append('')

    OUT.write_text('\n'.join(lines))
    print('\n'.join(lines[:40]))
    print(f'\nwrote {OUT}')


if __name__ == '__main__':
    main()
