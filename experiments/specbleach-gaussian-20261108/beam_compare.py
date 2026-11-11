"""Compare Whisper beam widths (1, 2, 3, 5) on identical confirmation samples.

Reads the beam-tagged result directories and prints, per (condition, SNR, beam):
trimmed pooled WER with the worst of 8 samples dropped, plus S/D/I totals and
the per-sample spread that the trimming removes.
"""
import csv, glob
from collections import defaultdict
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
R = LAB / 'work/gaussian_eval/ssb_disjoint_results'
DIRS = {1: 'specbleach_confirm_beam1', 2: 'beam_sweep', 3: 'beam_sweep', 5: 'specbleach_confirm_beam5'}


def load(dirname, beam=None):
    rows = []
    for p in glob.glob(str(R / dirname / '*.csv')):
        for r in csv.DictReader(open(p)):
            rows.append(r)
    return rows


def bucket(rows, cond, snr, drop=1):
    per = {}
    for r in rows:
        if r['condition'] != cond or float(r['snr_db']) != snr:
            continue
        k = (r['clip_id'], r['noise_seed'])
        e = per.setdefault(k, {'S': 0.0, 'D': 0.0, 'I': 0.0, 'n': 0.0})
        e['S'] += int(r['S']); e['D'] += int(r['D']); e['I'] += int(r['I'])
        e['n'] += int(r['reference_words'])
    if not per:
        return None
    samples = sorted(per.items(), key=lambda kv: (kv[1]['S'] + kv[1]['D'] + kv[1]['I']) / max(kv[1]['n'], 1))
    kept = samples[:max(len(samples) - drop, 1)]
    S = sum(v['S'] for _, v in kept); D = sum(v['D'] for _, v in kept)
    I = sum(v['I'] for _, v in kept); n = sum(v['n'] for _, v in kept)
    worst = samples[-1][1] if len(samples) > len(kept) else None
    return {'wer': 100 * (S + D + I) / max(n, 1), 'S': S, 'D': D, 'I': I, 'n': n,
            'samples': len(samples), 'kept': len(kept),
            'worst_wer': (100 * (worst['S'] + worst['D'] + worst['I']) / max(worst['n'], 1)) if worst else None}


def main():
    b1 = load('specbleach_confirm_beam1')
    b2 = load('beam2')
    b3 = load('beam3')
    b5 = load('specbleach_confirm_beam5')

    conds = ['unprocessed', 'dpdfnet8',
             'specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.3']
    snrs = [0.0, -5.0]
    print(f"{'condition':34s}{'SNR':>6} {'beam':>4} {'WER':>7} {'S':>5} {'D':>5} {'I':>5} "
          f"{'n':>5} {'samples':>8} {'dropped':>8}")
    for c in conds:
        for s in snrs:
            for beam, rows in ((1, b1), (2, b2), (3, b3), (5, b5)):
                t = bucket(rows, c, s)
                if not t:
                    continue
                print(f'{c[:34]:34s}{s:+6.1f} {beam:4d} {t["wer"]:7.2f} {t["S"]:5.0f} {t["D"]:5.0f} '
                      f'{t["I"]:5.0f} {t["n"]:5.0f} {t["samples"]:8d} '
                      f'{(t["worst_wer"] if t["worst_wer"] is not None else 0):8.1f}')


if __name__ == '__main__':
    main()
