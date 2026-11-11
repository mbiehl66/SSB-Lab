"""Aggregate the conventional-chain sweep: 5 samples per bucket, worst dropped."""
import csv, glob, sys
from collections import defaultdict
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
R = LAB / 'work/gaussian_eval/ssb_disjoint_results' / 'cf3_screen'
OUT = Path(__file__).resolve().parent / 'RESULTS.md'


def load():
    rows = []
    for p in glob.glob(str(R / '*.csv')):
        rows += list(csv.DictReader(open(p)))
    return rows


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
    return {'S': 100 * S / n, 'D': 100 * D / n, 'I': 100 * I / n,
            'wer': 100 * (S + D + I) / n, 'w2': 100 * (S + D + 2 * I) / n,
            'samples': len(s), 'kept': len(kept)}


def main():
    rows = load()
    conds = sorted({r['condition'] for r in rows})
    snrs = sorted({float(r['snr_db']) for r in rows})
    lines = ['# Conventional three-filter chain: order and strength sweep', '',
             'Development clips (5 clips, 1 seed), beam=2, 5 samples per bucket,',
             'worst sample dropped. SNRs -10, -5, 0 dB.', '',
             '| condition | ' + ' | '.join(f'{s:+.0f} dB' for s in snrs) + ' | mean |',
             '|---|' + '---|' * len(snrs) + '---|']
    for c in conds:
        cells, vals = [], []
        for s in snrs:
            t = bucket(rows, c, s)
            if t:
                cells.append(f"{t['wer']:.1f}")
                vals.append(t['wer'])
            else:
                cells.append('–')
        mean = f'{sum(vals)/len(vals):.1f}' if vals else '–'
        label = c.replace('cf3:order=', '').replace('s_', '').replace('|', '>')
        lines.append(f'| {label} | ' + ' | '.join(cells) + f' | {mean} |')
    lines.append('')

    lines += ['## Error composition (S / D / I per 100 words)', '',
              '| condition | SNR | S | D | I | samples |', '|---|---|---|---|---|---|']
    for c in conds:
        for s in snrs:
            t = bucket(rows, c, s)
            if t:
                lines.append(f"| {c.replace('cf3:order=', '')[:52]} | {s:+.0f} | {t['S']:.1f} | "
                             f"{t['D']:.1f} | {t['I']:.1f} | {t['samples']} |")
    lines.append('')

    # confirmation set: 6 samples (2 clips x 3 seeds), worst dropped -> 5 kept
    cdir = LAB / 'work/gaussian_eval/ssb_disjoint_results' / 'cf3_confirm'
    crows = []
    for p in glob.glob(str(cdir / '*.csv')):
        crows += list(csv.DictReader(open(p)))
    if crows:
        lines += ['', '## Confirmation speakers (6 samples, worst dropped -> 5 kept)', '',
                  '| condition | ' + ' | '.join(f'{s:+.0f} dB' for s in snrs) + ' |',
                  '|---|' + '---|' * len(snrs)]
        for c in sorted({r['condition'] for r in crows}):
            cells = []
            for s in snrs:
                t = bucket(crows, c, s)
                cells.append(f"{t['wer']:.1f} ({t['kept']}/{t['samples']})" if t else '–')
            lines.append(f"| {c.replace('cf3:order=', '').replace('s_', '').replace('|', '>')} | "
                         + ' | '.join(cells) + ' |')
        lines.append('')

    OUT.write_text('\n'.join(lines))
    print('\n'.join(lines))
    print(f'\nwrote {OUT}')


if __name__ == '__main__':
    main()
