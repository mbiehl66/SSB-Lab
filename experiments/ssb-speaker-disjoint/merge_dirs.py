"""Merge observations.csv from several results directories into one.

Usage: python merge_dirs.py <out_name> <dir1> <dir2> ...
Directories are resolved relative to work/gaussian_eval/ssb_disjoint_results.
"""
import csv, sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent.parent / 'work/gaussian_eval/ssb_disjoint_results'


def main():
    out_name, dirs = sys.argv[1], sys.argv[2:]
    rows = []
    for d in dirs:
        base = RESULTS / d
        if (base / 'observations.csv').exists():
            files = [base / 'observations.csv']
        else:
            files = sorted(base.glob('*.csv'))
        n = len(rows)
        for f in files:
            rows += list(csv.DictReader(open(f)))
        print(f'{d}: +{len(rows)-n} rows')
    dest = RESULTS / out_name
    dest.mkdir(parents=True, exist_ok=True)
    with open(dest / 'observations.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print(f'merged {len(rows)} rows -> {dest}')


if __name__ == '__main__':
    main()
