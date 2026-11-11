"""Write listening-ready FLACs for the confirmation comparison (Step 4 deliverable).

Produces the scored-region excerpt for each condition at 0 dB on one confirmation
clip, plus the unprocessed reference. Run only when asked to package results.

  python make_listening.py --clip test_4077_13751_0000 --snr 0 \
      --engines unprocessed dpdfnet2 wdsp_standard
"""
import argparse, sys
from pathlib import Path
import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_eval

OUT = run_eval.ROOT / 'ssb_disjoint_results' / 'listening'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--clip', default='test_4077_13751_0000')
    ap.add_argument('--snr', type=float, default=0.0)
    ap.add_argument('--engines', nargs='+', default=['unprocessed', 'dpdfnet2', 'wdsp_standard'])
    ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    meta = run_eval.clip_metadata(a.clip)
    clean = run_eval.load_clip_from_zip(a.clip)
    istart = round(meta['eval_start_s'] * 8000)
    seed = run_eval.mixture_seed(meta['speaker_id'], a.clip, a.snr, a.seed, 'disjoint')
    mixed = run_eval.prepare_mixed(clean, a.snr, np.random.default_rng(seed), interval_start=istart)

    for eng in a.engines:
        y = run_eval.apply_engine(eng, mixed)
        label = eng.replace(':', '_').replace(',', '-').replace('=', '')
        path = OUT / f"{a.clip}_{a.snr:+.1f}dB_seed{a.seed}_{label}.flac"
        sf.write(path, y[istart:].astype(np.float32), 8000)
        print(f'wrote {path}')
    ref = OUT / f"{a.clip}_reference.txt"
    ref.write_text(meta['reference_text'])
    print(f'wrote {ref}')


if __name__ == '__main__':
    main()
