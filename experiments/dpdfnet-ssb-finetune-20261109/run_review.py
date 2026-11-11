#!/usr/bin/env python3
"""Review each 100-step checkpoint with a 3 s WRR probe across all SNR levels.

For each step N in STEPS this waits for the trainer to save
checkpoints/dpdfnet8_8khz_ssb_step{N}.pth, exports it to 8k_{N}.onnx, runs the
speaker-disjoint harness on one 3 s clip for each SNR in SNRS with 2 worker
processes, and prints the weighted WRR for unprocessed vs the fine-tuned model.

Usage: run_review.py [--steps 100 200 ...] [--clip ID] [--snrs -10 -5 0 5 10] [--jobs 2]
"""

import argparse, subprocess, sys, time
from pathlib import Path
import pandas as pd
import os

HERE = Path(__file__).resolve().parent
LAB = HERE.parent.parent
CKPT = HERE / 'checkpoints'
EVAL = LAB / 'experiments' / 'ssb-speaker-disjoint' / 'run_eval.py'
SCORE = HERE / 'score_wrr.py'
RESULTS = LAB / 'work' / 'gaussian_eval' / 'ssb_disjoint_results'


def wait_for(path, poll_s=60):
    while not path.exists():
        time.sleep(poll_s)


def review(step, clip, snr, seconds, jobs):
    pth = CKPT / f'dpdfnet8_8khz_ssb_step{step}.pth'
    onnx = CKPT / f'8k_{step}.onnx'
    if not pth.exists():
        print(f'[review] step {step}: checkpoint missing, skipping', flush=True)
        return
    if not onnx.exists() or onnx.stat().st_mtime < pth.stat().st_mtime:
        print(f'[review] step {step}: exporting {pth.name} -> {onnx.name}', flush=True)
        subprocess.run([sys.executable, str(HERE / 'export_ckpt8k.py'), str(pth), str(onnx)],
                       check=True)
    out_name = f'review_step{step}'
    print(f'[review] step {step}: evaluating {clip} at {snr:+.1f} dB, {seconds:g} s', flush=True)
    subprocess.run([
        sys.executable, str(EVAL),
        '--eval', 'smoke',
        '--clips', clip,
        '--snrs', str(snr),
        '--max-seconds', str(seconds),
        '--engines', 'unprocessed', f'dpdfnet8_ft8k:step={step}',
        '--jobs', str(jobs),
        '--out-name', out_name,
    ], check=True)
    # Aggregate observations across SNRs into a combined file
    out_dir = RESULTS / out_name
    combined_path = out_dir / 'observations_combined.csv'
    obs_path = out_dir / 'observations.csv'
    if os.path.exists(obs_path):
        new_df = pd.read_csv(obs_path)
        if os.path.exists(combined_path):
            combined_df = pd.read_csv(combined_path)
            combined_df = pd.concat([combined_df, new_df], ignore_index=True)
        else:
            combined_df = new_df
        combined_df.to_csv(combined_path, index=False)
        # Copy combined to observations.csv for backward compatibility
        combined_df.to_csv(obs_path, index=False)
    print(f'[review] step {step}: scoring WRR from {obs_path}', flush=True)
    subprocess.run([sys.executable, str(SCORE), str(obs_path), '--per-snr'], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--steps', type=int, nargs='+', default=[100, 200, 300, 400, 500])
    ap.add_argument('--clip', default='test_121_121726_0000')
    ap.add_argument('--snr', type=float, default=0.0, help='Deprecated: use --snrs')
    ap.add_argument('--snrs', type=float, nargs='+', default=[-10.0, -5.0, 0.0, 5.0, 10.0],
                    help='List of SNR values (dB)')
    ap.add_argument('--seconds', type=float, default=3.0)
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--poll', type=int, default=60)
    a = ap.parse_args()

    for step in a.steps:
        wait_for(CKPT / f'dpdfnet8_8khz_ssb_step{step}.pth', a.poll)
        for snr_val in a.snrs:
            review(step, a.clip, snr_val, a.seconds, a.jobs)


if __name__ == '__main__':
    main()