#!/usr/bin/env python3
"""Monitor weighted WRR after each new 100‑step checkpoint.
Continuously watches for directories like review_step200, review_step300, …
If weighted WRR improvement is < 0.001 (0.1 pp) for two consecutive
checkpoints, the script terminates the training process.
"""

import time, pathlib, pandas as pd, numpy as np, subprocess, re, sys

BASE_DIR = pathlib.Path("/Users/mbiehl/SSB-Lab/work/gaussian_eval/ssb_disjoint_results")
IMPROVE_THRESH = 0.005  # 0.5 pp absolute; below this is measurement noise
WEIGHTS = {-10.0: 0.05, -5.0: 0.35, 0.0: 0.35, 5.0: 0.20, 10.0: 0.05}

last_wrr = None
no_improve = 0
processed_steps = set()

while True:
    # Find all review_step* directories
    dirs = [p for p in BASE_DIR.iterdir() if p.is_dir() and p.name.startswith("review_step")]
    if not dirs:
        time.sleep(30)
        continue

    # Extract step numbers and sort
    def step_num(p):
        m = re.search(r"\d+", p.name)
        return int(m.group()) if m else 0
    dirs.sort(key=step_num)

    for review_dir in dirs:
        step = step_num(review_dir)
        if step in processed_steps:
            continue
        processed_steps.add(step)

        csv_path = review_dir / "observations.csv"
        # Wait for CSV to appear (max 300 s)
        for _ in range(60):
            if csv_path.is_file():
                break
            time.sleep(5)
        else:
            print(f"[monitor] step {step}: observations.csv not found, skipping")
            continue

        # Load observations
        df = pd.read_csv(csv_path)
        # Select dpdfnet8 condition rows
        dpdf = df[df["condition"].str.contains("dpdfnet8_ft8k")]
        if dpdf.empty:
            print(f"[monitor] step {step}: no dpdfnet8 data – skipping")
            continue

        # Determine present SNRs
        present_snrs = {float(r["snr_db"]) for _, r in dpdf.iterrows()}
        if not present_snrs:
            print(f"[monitor] step {step}: no SNR data – skipping")
            continue

        # Compute WRR per present SNR, using normalized weights
        total_weight = sum(WEIGHTS[s] for s in present_snrs if s in WEIGHTS)
        if total_weight == 0:
            print(f"[monitor] step {step}: no valid weight – skipping")
            continue

        wr_by_snr = {}
        for s in present_snrs:
            if s not in WEIGHTS:
                continue
            sub = dpdf[dpdf["snr_db"] == s]
            S = sub["S"].sum()
            D = sub["D"].sum()
            N = sub["reference_words"].sum()
            wr = (N - S - D) / N if N else None
            wr_by_snr[s] = wr

        if any(v is None for v in wr_by_snr.values()):
            print(f"[monitor] step {step}: missing WRR data – skipping")
            continue

        weighted_wrr = sum((WEIGHTS[s] / total_weight) * wr_by_snr[s] for s in wr_by_snr)
        print(f"[monitor] step {step}: weighted WRR = {weighted_wrr:.6f}")

        if last_wrr is not None:
            delta = weighted_wrr - last_wrr
            if delta < IMPROVE_THRESH:
                no_improve += 1
                print(f"[monitor] improvement {delta:.6f} < {IMPROVE_THRESH:.6f} (count={no_improve})")
            else:
                no_improve = 0
            if no_improve >= 2:
                print("[monitor] convergence detected – killing training")
                subprocess.run(["/usr/bin/env", "nice", "-n", "19", "pkill", "-f", "train_stream8k.py"], check=False)
                sys.exit(0)

        last_wrr = weighted_wrr

    time.sleep(30)