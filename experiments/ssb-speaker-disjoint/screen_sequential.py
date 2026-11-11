"""Robust, resumable ASR screening of WDSP Standard parameters (development speakers).

Writes one row per (clip, engine) and appends to CSV after every engine, so a
crash or timeout never loses completed work. Runs single-process by design:
long-lived worker pools proved fragile on this host.

Grid (covers every axis, 7 engines incl. stock anchor):
  mask_floor_db {-20, -16, -12} x attack_ms {5, 20} x release_ms {100}
  plus stock default (-20 dB, no smoothing)
Clips: one 30 s scored-anchored window per development speaker, 0 dB, beam=1.
"""
import csv, sys, time
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_eval

OUT = run_eval.ROOT / 'ssb_disjoint_results' / 'stage_b_screen_beam1'
CLIPS = ['test_121_121726_0000', 'test_1221_135767_0001',
         'test_1284_134647_0000', 'test_1995_1837_0000',
         'test_2830_3980_0000', 'test_2961_961_0001'][:4]
WINDOW = 40.0
SNR = 0.0
BEAM = 1

ENGINES = ['wdsp_standard'] + [
    f'wdsp_standard:mask_floor_db={f},att_ms={a},rel_ms=100.0'
    for f in (-20.0, -16.0, -12.0) for a in (5.0, 20.0)
]


def main():
    import argparse
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument('--clips', nargs='+', default=CLIPS)
    ap.add_argument('--engines', nargs='+', default=ENGINES)
    ap.add_argument('--window', type=float, default=WINDOW)
    ap.add_argument('--snr', type=float, default=SNR)
    ap.add_argument('--beam', type=int, default=BEAM)
    ap.add_argument('--out-name', default=OUT.name)
    a = ap.parse_args()

    OUT = OUT.parent / a.out_name
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / 'observations.csv'
    rows, done = [], set()
    if path.exists():
        rows = list(csv.DictReader(open(path)))
        done = {(r['clip_id'], r['condition']) for r in rows}
        print(f'resuming: {len(rows)} rows already present')

    def append(new):
        rows.extend(new)
        with open(path, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)

    t0 = time.time()
    for clip in a.clips:
        for eng in a.engines:
            if (clip, eng) in done:
                continue
            spec = (clip, a.snr, 0, 'disjoint', (eng,), a.beam, a.window)
            try:
                new = run_eval.run_case(spec)
            except Exception as e:
                print('ERROR', clip, eng, repr(e), flush=True)
                continue
            append(new)
            r = new[0]
            print(f"{clip:28s} {eng:56s} WER {r['WER_pct']:6.2f} "
                  f"S{r['S']} D{r['D']} I{r['I']} n={r['reference_words']} "
                  f"({time.time()-t0:.0f}s)", flush=True)

    print(f'done in {time.time()-t0:.0f}s, {len(rows)} rows -> {path}')


if __name__ == '__main__':
    main()
