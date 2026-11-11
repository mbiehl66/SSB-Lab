"""Rank libspecbleach screening configurations by pooled dev-set WER at 0 dB."""
import csv
from pathlib import Path
from collections import defaultdict

R = Path(__file__).resolve().parent.parent.parent / 'work/gaussian_eval/ssb_disjoint_results/specbleach_screen/observations.csv'


def main():
    rows = list(csv.DictReader(open(R)))
    agg = defaultdict(lambda: {'S': 0, 'D': 0, 'I': 0, 'N': 0, 'clips': set()})
    for r in rows:
        a = agg[r['condition']]
        a['S'] += int(r['S']); a['D'] += int(r['D']); a['I'] += int(r['I'])
        a['N'] += int(r['reference_words']); a['clips'].add(r['clip_id'])
    out = []
    for c, a in agg.items():
        out.append((100 * (a['S'] + a['D'] + a['I']) / max(a['N'], 1), c, a))
    out.sort()
    print(f"{'WER':>7}  {'clips':>5}  {'n':>5}  condition")
    for wer, c, a in out:
        print(f'{wer:7.2f}  {len(a["clips"]):5d}  {a["N"]:5d}  {c}')
    print('\nfull-coverage ranking only:')
    full = [t for t in out if len(t[2]['clips']) == max(len(a['clips']) for _, _, a in out)]
    for wer, c, a in full:
        print(f'{wer:7.2f}  {c}')


if __name__ == '__main__':
    main()
