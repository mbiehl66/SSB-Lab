"""Run one condition sequentially over a case list, writing rows as it goes.

Single-process by design (no worker pools), so it can be launched several times in
parallel, one per condition, and resumed after any interruption.

  python run_single_engine.py --engine dpdfnet2 --mode confirm --beam 5 --seeds 3 \
      --snrs -10 -7.5 -5 -2.5 0 2.5 5 --out-name confirm_beam5

Rows are appended to  <out>/<engine_slug>.csv  after every completed case.
"""
import argparse, csv, sys, time
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_eval

RESULTS = run_eval.ROOT / 'ssb_disjoint_results'


def slug(engine):
    return (engine.replace(':', '_').replace(',', '-').replace('=', '')
            .replace('.', 'p').replace('|', '-'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--engine', required=True)
    ap.add_argument('--mode', choices=['develop', 'confirm'], required=True)
    ap.add_argument('--beam', type=int, default=2)
    ap.add_argument('--seeds', type=int, default=3)
    ap.add_argument('--snrs', type=float, nargs='+', required=True)
    ap.add_argument('--clips', nargs='+', default=None)
    ap.add_argument('--max-seconds', type=float, default=None)
    ap.add_argument('--out-name', required=True)
    a = ap.parse_args()

    speakers = (run_eval.DEVELOPMENT_SPEAKERS if a.mode == 'develop'
                else run_eval.CONFIRMATION_SPEAKERS)
    clips = a.clips or [c for _, cs in speakers for c in cs]

    out = RESULTS / a.out_name
    out.mkdir(parents=True, exist_ok=True)
    path = out / f'{slug(a.engine)}.csv'

    rows, done = [], set()
    if path.exists():
        rows = list(csv.DictReader(open(path)))
        done = {(r['clip_id'], float(r['snr_db']), int(r['noise_seed'])) for r in rows}
        print(f'{a.engine}: resuming with {len(rows)} rows')

    def append(new):
        rows.extend(new)
        with open(path, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)

    for clip in clips:
        meta = run_eval.clip_metadata(clip)
        for snr in a.snrs:
            for seed_i in range(a.seeds):
                if (clip, float(snr), seed_i) in done:
                    continue
                spec = (clip, snr, seed_i, 'disjoint', (a.engine,), a.beam, a.max_seconds)
                t0 = time.time()
                try:
                    new = run_eval.run_case(spec)
                except Exception as e:
                    print('ERROR', clip, snr, seed_i, repr(e), flush=True)
                    continue
                append(new)
                r = new[0]
                print(f"{a.engine[:44]:44s} {clip} {snr:+5.1f} s{seed_i} "
                      f"WER {r['WER_pct']:6.2f} S{r['S']}D{r['D']}I{r['I']} "
                      f"n={r['reference_words']} ({time.time()-t0:.0f}s)", flush=True)

    print(f'{a.engine}: complete, {len(rows)} rows -> {path}')


if __name__ == '__main__':
    main()
