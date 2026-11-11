"""Final confirmation tables under the adopted policy: beam=2, 8 samples per
bucket, worst sample dropped, plain and insertion-weighted WER."""
import csv, glob
from collections import defaultdict
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
R = LAB / 'work/gaussian_eval/ssb_disjoint_results' / 'confirm_beam2'
OUT = Path(__file__).resolve().parent / 'RESULTS_beam2.md'
WI = 2.0


def load():
    rows = []
    for p in glob.glob(str(R / '*.csv')):
        rows += list(csv.DictReader(open(p)))
    for r in rows:
        for k in ('S', 'D', 'I', 'reference_words', 'snr_db'):
            r[k] = float(r[k])
        r['noise_seed'] = int(float(r['noise_seed']))
    return rows


def label(c):
    if c == 'unprocessed':
        return 'Raw'
    if c == 'dpdfnet2':
        return 'DPDFNet-2'
    if c == 'dpdfnet8':
        return 'DPDFNet-8'
    if c.startswith('specbleach'):
        d = dict(p.split('=', 1) for p in c.split(':', 1)[1].split(','))
        return f"specbleach mask {float(d.get('masking_depth', 0)):.1f}"
    return c


def bucket(rows, cond, snr, drop=1):
    per = {}
    for r in rows:
        if r['condition'] != cond or r['snr_db'] != snr:
            continue
        e = per.setdefault((r['clip_id'], r['noise_seed']), {'S': 0.0, 'D': 0.0, 'I': 0.0, 'n': 0.0})
        e['S'] += r['S']; e['D'] += r['D']; e['I'] += r['I']; e['n'] += r['reference_words']
    if not per:
        return None
    samples = sorted(per.items(), key=lambda kv: (kv[1]['S'] + kv[1]['D'] + kv[1]['I']) / max(kv[1]['n'], 1))
    kept = samples[:max(len(samples) - drop, 1)]
    S = sum(v['S'] for _, v in kept); D = sum(v['D'] for _, v in kept)
    I = sum(v['I'] for _, v in kept); n = sum(v['n'] for _, v in kept)
    return {'S': S, 'D': D, 'I': I, 'n': n, 'samples': len(samples),
            'wer': 100 * (S + D + I) / max(n, 1),
            'wer_i2': 100 * (S + D + WI * I) / max(n, 1)}


def main():
    rows = load()
    conds = sorted({r['condition'] for r in rows})
    snrs = sorted({r['snr_db'] for r in rows})
    lines = ['# Confirmation at beam=2 (policy default)', '',
             '8 samples per bucket (2 clips x 4 seeds), worst sample dropped,',
             '7 pooled. Weighted WER counts insertions twice.', '']

    for key, title in (('wer', 'Plain WER'), ('wer_i2', 'Insertion-weighted WER (I x2)')):
        lines += [f'## {title}', '', '| Condition | ' + ' | '.join(f'{s:+.1f}' for s in snrs) + ' |',
                  '|---|' + '---|' * len(snrs)]
        for c in conds:
            cells = []
            for s in snrs:
                t = bucket(rows, c, s)
                cells.append(f"{t[key]:.1f}" if t else '–')
            lines.append(f'| {label(c)} | ' + ' | '.join(cells) + ' |')
        lines.append('')

    lines += ['## Error breakdown (all SNRs pooled)', '',
              '| Condition | S | D | I | samples |', '|---|---|---|---|---|']
    for c in conds:
        S = sum(r['S'] for r in rows if r['condition'] == c)
        D = sum(r['D'] for r in rows if r['condition'] == c)
        I = sum(r['I'] for r in rows if r['condition'] == c)
        n = sum(1 for r in rows if r['condition'] == c)
        lines.append(f'| {label(c)} | {S:.0f} | {D:.0f} | {I:.0f} | {n} |')
    lines.append('')

    OUT.write_text('\n'.join(lines))
    print('\n'.join(lines))
    print(f'\nwrote {OUT}')


if __name__ == '__main__':
    main()
