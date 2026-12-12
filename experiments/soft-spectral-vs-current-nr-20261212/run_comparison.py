#!/usr/bin/env python3
"""Matched WRR comparison: app soft spectral levels vs current 15-step profile.

Run from an SSB-Lab checkout with the existing project ASR environment. Supply
the LibriSpeech FLAC-part directory, 48 kHz soft-filter outputs, and local ASR
model directory. This evaluates the repository's calibrated offline profile,
not IC-7300 firmware or recorded radio output.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import scipy
from scipy.signal import resample_poly
import ctranslate2
import faster_whisper
from faster_whisper import WhisperModel


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EXPERIMENTS = REPO / "experiments"
CURRENT_NR = EXPERIMENTS / "nr-dial-calibration-20261211"
PREVIOUS_PROFILE = EXPERIMENTS / "nr-dial-refinement-20261211" / "previous_profile.json"
sys.path.insert(0, str(CURRENT_NR))

from eval_lib import build_cases, mixture, SNR_LIST, counts  # noqa: E402
from optimize import BASE, apply  # noqa: E402


MODEL_SHA256 = "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef"
TOKENIZER_SHA256 = "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df"
SPECTRAL_LEVELS = (3, 7, 10)
WEIGHTS = {-10: 0.10, -5: 0.325, 0: 0.325, 5: 0.20, 10: 0.05}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--data-root", type=Path, required=True,
                   help="Directory containing SSB_LibriSpeech_FLAC_part_*.zip")
    p.add_argument("--processed-dir", type=Path, required=True,
                   help="Directory with 48 kHz *_level3/7/10.f32 outputs")
    p.add_argument("--model-dir", type=Path, required=True,
                   help="Local Faster-Whisper base.en model directory")
    p.add_argument("--output-dir", type=Path, default=HERE / "results")
    return p.parse_args()


def main():
    args = parse_args()
    model_dir = args.model_dir.resolve()
    assert sha256(model_dir / "model.bin") == MODEL_SHA256
    assert sha256(model_dir / "tokenizer.json") == TOKENIZER_SHA256
    profile = json.loads(PREVIOUS_PROFILE.read_text())["levels"]
    model = WhisperModel(str(model_dir), device="cpu", compute_type="int8",
                         cpu_threads=3, local_files_only=True)

    def transcribe(audio8):
        audio16 = resample_poly(np.asarray(audio8, dtype=np.float32), 2, 1).astype(np.float32)
        segments, _ = model.transcribe(
            audio16, language="en", beam_size=2, temperature=0,
            condition_on_previous_text=False, vad_filter=False)
        return " ".join(segment.text for segment in segments)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    cases = build_cases(args.data_root, split="test", n_speakers=4)
    rows = []
    for case in cases:
        for snr in SNR_LIST:
            speech, noise = mixture(case, snr, seed=0)
            mixture8 = (speech + noise).astype(np.float32)
            offset = case["offset"]
            systems = [("NR off", mixture8)]

            # Use the nearest realizable 1–15 setting from the current profile.
            nr_params = min(profile, key=lambda q: abs(q["calibration_snr"] - snr))
            nr_config = {**BASE, **nr_params}
            speech_nr, noise_nr = apply(speech, noise, nr_config)
            systems.append(("Current calibrated 15-step NR profile", speech_nr + noise_nr))

            for level in SPECTRAL_LEVELS:
                path = args.processed_dir / f"{case['id']}_snr{snr:+03d}_level{level}.f32"
                processed48 = np.fromfile(path, dtype="<f4")
                processed8 = resample_poly(processed48[2048:], 1, 6).astype(np.float32)
                systems.append((f"Soft spectral L{level}", processed8))

            for method, audio in systems:
                hypothesis = transcribe(np.ascontiguousarray(audio[offset:], dtype=np.float32))
                row = {
                    "case": case["id"], "speaker": case["speaker"], "snr": snr,
                    "method": method, **counts(case["ref"], hypothesis),
                    "hypothesis": hypothesis,
                }
                row["WRR_pct"] = 100 * (row["N"] - row["S"] - row["D"]) / row["N"]
                rows.append(row)
        print(f"scored {case['speaker']}: {len(rows)} observations", flush=True)

    summaries = []
    for method in sorted({row["method"] for row in rows}):
        for snr in SNR_LIST:
            group = [r for r in rows if r["method"] == method and r["snr"] == snr]
            n = sum(r["N"] for r in group)
            s = sum(r["S"] for r in group)
            d = sum(r["D"] for r in group)
            i = sum(r["I"] for r in group)
            summaries.append({
                "method": method, "snr": snr, "clips": len(group), "N": n,
                "S": s, "D": d, "I": i, "correct": n - s - d,
                "WRR_pct": 100 * (n - s - d) / n,
            })
    weighted = []
    for method in sorted({row["method"] for row in rows}):
        by_snr = {r["snr"]: r for r in summaries if r["method"] == method}
        weighted.append({
            "method": method,
            "weighted_WRR_pct": sum(WEIGHTS[snr] * by_snr[snr]["WRR_pct"]
                                    for snr in WEIGHTS),
        })

    model_manifest = {
        "faster_whisper": faster_whisper.__version__,
        "ctranslate2": ctranslate2.__version__,
        "numpy": np.__version__, "scipy": scipy.__version__,
        "model_sha256": MODEL_SHA256, "tokenizer_sha256": TOKENIZER_SHA256,
        "beam_size": 2, "temperature": 0, "vad_filter": False,
        "condition_on_previous_text": False, "seed": 0,
    }
    (args.output_dir / "manifest.json").write_text(json.dumps(model_manifest, indent=2) + "\n")
    with (args.output_dir / "observations.jsonl").open("w") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    for filename, data in (("summary_by_snr.csv", summaries), ("weighted_wrr.csv", weighted)):
        with (args.output_dir / filename).open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    print(json.dumps({"versions": model_manifest, "weighted_WRR": weighted}, indent=2))


if __name__ == "__main__":
    main()
