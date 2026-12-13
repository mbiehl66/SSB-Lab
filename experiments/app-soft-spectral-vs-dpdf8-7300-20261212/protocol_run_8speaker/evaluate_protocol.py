#!/usr/bin/env python3
"""Run the eight-speaker SSB WRR comparison and its five-SNR weighted summary."""
import csv
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import scipy
from scipy import signal as sig

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LEGACY = HERE / "legacy_reference"
sys.path.insert(0, str(LEGACY))
from eval_lib import Cache, build_cases, digest, mixture, pooled  # noqa: E402
from adaptive import adaptive  # noqa: E402
from psd import apply as legacy_apply, estimate as psd_estimate, features  # noqa: E402
from weighted_metrics import WEIGHTS, weighted_summary  # noqa: E402

DATA_ROOT = Path(os.environ.get("SSB_EVAL_DATA", "/tmp/ssb_eval/data"))
ASR_ROOT = Path(os.environ.get("SSB_ASR_MODEL", "/tmp/ssb_asr_model"))
WORK = HERE / ".work"
ASR_CACHE = HERE / "asr_cache.jsonl"
OBSERVATIONS = HERE / "per_clip_results.jsonl"
NOISE_RESULTS = HERE / "noise_only_diagnostics.csv"
SUMMARY = HERE / "summary.csv"
EXCLUSIONS = HERE / "exclusions.csv"
MANIFEST = HERE / "manifest.json"
WEIGHTED = HERE / "weighted_wrr.csv"
PROFILE = HERE / "snr_mapped_soft_profile.csv"
SEED = 0
# Complete the project's five-SNR weighted WRR grid, including +10 dB.
SNRS = [-10, -5, 0, 5, 10]
LEVELS = list(range(1, 11))
WET = 0.95


def sha(data):
    return hashlib.sha256(data).hexdigest()


def strength_for_level(level):
    dial15 = [0.95, 0.93214, 0.91429, 0.9, 0.9, 0.9, 0.85, 0.725,
              0.6, 0.50714, 0.43571, 0.36429, 0.30714, 0.25357, 0.2]
    pos = (level - 1) * 14 / 9
    lo = math.floor(pos)
    hi = min(14, lo + 1)
    frac = pos - lo
    alpha = dial15[lo] * (1 - frac) + dial15[hi] * frac
    calibrated = (1 - alpha) / 0.8
    position = (level - 1) / 9
    return max(0.0, min(1.0, 0.8 * calibrated + 0.2 * position))


def measured_snr(s, n, offset):
    ss = float(np.mean(np.square(s[offset:], dtype=np.float64)))
    nn = float(np.mean(np.square(n[offset:], dtype=np.float64)))
    return 10.0 * math.log10(max(ss, 1e-30) / max(nn, 1e-30))


def float_bytes(x):
    return np.ascontiguousarray(x, dtype="<f4").tobytes()


def resample16(x, source_rate):
    if source_rate == 8000:
        y = sig.resample_poly(x, 2, 1)
    elif source_rate == 48000:
        y = sig.resample_poly(x, 1, 3)
    else:
        raise ValueError(source_rate)
    return np.ascontiguousarray(y, dtype=np.float32)


def get_node():
    node = shutil.which("node")
    if node:
        return node
    candidate = "/opt/codex/runtimes/codex-primary-runtime/dependencies/node/bin/node"
    if Path(candidate).exists():
        return candidate
    raise RuntimeError("Node.js is unavailable")


def app_outputs(audio8, label, node):
    """Run the exact copied app AudioWorklet at 48 kHz; return levels 1..10."""
    WORK.mkdir(parents=True, exist_ok=True)
    audio48 = np.ascontiguousarray(sig.resample_poly(audio8, 6, 1), dtype=np.float32)
    input_path = WORK / f"{label}.input.f32"
    prefix = WORK / label
    input_path.write_bytes(float_bytes(audio48))
    run = subprocess.run(
        [node, str(HERE / "run_worklet.js"), str(input_path), str(prefix)],
        check=True, capture_output=True, text=True,
    )
    outputs = {}
    for level in LEVELS:
        path = Path(f"{prefix}.level{level}.f32")
        out48 = np.fromfile(path, dtype="<f4")
        if len(out48) != len(audio48):
            raise RuntimeError(f"worklet length mismatch at level {level}: {len(out48)} != {len(audio48)}")
        outputs[level] = out48
        path.unlink()
    input_path.unlink()
    return outputs, run.stdout.strip()


def choose_legacy_profile(profile, snr):
    return min(profile["levels"], key=lambda p: abs(float(p["calibration_snr"]) - snr))


def score_parts(reference, audio16, cache):
    audio = np.ascontiguousarray(audio16, dtype="<f4")
    cache_key = digest(audio.tobytes() + json.dumps(
        [ASR_ID, reference, "word-regex-v1"], sort_keys=True
    ).encode())
    was_hit = cache_key in cache.rows
    scored = cache.score(audio, reference)
    return scored, cache_key, was_hit


def load_rows(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def append_jsonl(path, row):
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def write_csv(path, rows, fields=None):
    if not rows:
        return
    fields = fields or list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def counts_summary(rows, label, method, snr):
    if not rows:
        return None
    n = sum(int(r["N"]) for r in rows)
    s = sum(int(r["S"]) for r in rows)
    d = sum(int(r["D"]) for r in rows)
    i = sum(int(r["I"]) for r in rows)
    return {
        "evaluation_set": label, "method": method, "snr_db": snr,
        "clips": len(rows), "N": n, "S": s, "D": d, "I": i,
        "WRR_pct": 100.0 * (n - s - d) / n if n else None,
        "WER_pct": 100.0 * (s + d + i) / n if n else None,
        "WER_i2_pct": 100.0 * (s + d + 2 * i) / n if n else None,
    }


def summarize(observations):
    methods = sorted({r["method"] for r in observations})
    exclusions = []
    summaries = []
    for snr in SNRS:
        bucket = [r for r in observations if int(r["snr_db"]) == snr]
        raw_bucket = [r for r in bucket if r["method"] == "Raw / NR off"]
        # Keep intermediate resume checkpoints valid while a bucket is still filling.
        if len(raw_bucket) != 8 or any(
            sum(r["method"] == method for r in bucket) != 8 for method in methods
        ):
            continue
        raw_rank = sorted(raw_bucket, key=lambda r: (-r["WER_pct"], r["case_id"]))
        raw_max = max(r["WER_pct"] for r in raw_bucket)
        raw_ties = sorted(r["case_id"] for r in raw_bucket if abs(r["WER_pct"] - raw_max) < 1e-9)
        paired_drop = raw_rank[0]["case_id"]
        for method in methods:
            rows = [r for r in bucket if r["method"] == method]
            max_wer = max(r["WER_pct"] for r in rows)
            ties = sorted(r["case_id"] for r in rows if abs(r["WER_pct"] - max_wer) < 1e-9)
            ordered = sorted(rows, key=lambda r: (-r["WER_pct"], r["case_id"]))
            method_drop = ordered[0]["case_id"]
            exclusions.append({
                "snr_db": snr, "method": method,
                "method_worst_wer_case_excluded": method_drop,
                "method_worst_wer_ties": ";".join(ties),
                "paired_raw_worst_wer_case_excluded": paired_drop,
                "paired_raw_worst_wer_ties": ";".join(raw_ties),
                "tie_rule": "highest WER; lexicographically first case_id",
            })
            summaries.append(counts_summary(rows, "all8", method, snr))
            summaries.append(counts_summary(
                [r for r in rows if r["case_id"] != method_drop],
                "method_trimmed7", method, snr,
            ))
            summaries.append(counts_summary(
                [r for r in rows if r["case_id"] != paired_drop],
                "paired7_raw_exclusion", method, snr,
            ))
    for label in ["all8", "method_trimmed7", "paired7_raw_exclusion"]:
        for method in methods:
            rows = [r for r in summaries if r["evaluation_set"] == label and r["method"] == method]
            if not rows:
                continue
            n, s, d, i = (sum(int(r[k]) for r in rows) for k in ["N", "S", "D", "I"])
            total_clips = sum(int(r["clips"]) for r in rows)
            summaries.append({
                "evaluation_set": f"{label}_all_snr_micro", "method": method,
                "snr_db": "ALL_SNRS", "clips": total_clips, "N": n,
                "S": s, "D": d, "I": i,
                "WRR_pct": 100.0 * (n - s - d) / n,
                "WER_pct": 100.0 * (s + d + i) / n,
                "WER_i2_pct": 100.0 * (s + d + 2 * i) / n,
            })
    return summaries, exclusions


def weighted_outputs(observations, exclusions):
    """Write v2 weighted WRR and the post-hoc SNR-mapped soft profile."""
    methods = sorted({r["method"] for r in observations})
    exclusion_by_key = {(int(r["snr_db"]), r["method"]): r for r in exclusions}
    optimized_method = "7300 optimized development profile"

    def bucket(method, snr, evaluation_set):
        selected = [r for r in observations
                    if r["method"] == method and int(r["snr_db"]) == snr]
        exclusion = exclusion_by_key[(snr, method)]
        if evaluation_set == "method_trimmed7":
            drop = exclusion["method_worst_wer_case_excluded"]
        elif evaluation_set == "paired7_raw_exclusion":
            drop = exclusion["paired_raw_worst_wer_case_excluded"]
        else:
            drop = None
        if drop is not None:
            selected = [r for r in selected if r["case_id"] != drop]
        return {
            "snr": snr,
            **{k: sum(int(r[k]) for r in selected) for k in ("N", "S", "D", "I")},
        }

    # Select each soft level on all-eight WRR, with lower WER_i2 as the tie-break.
    profile = {}
    for snr in WEIGHTS:
        options = []
        for level in LEVELS:
            method = f"Soft spectral level {level}"
            cell = bucket(method, snr, "all8")
            n, s, d, i = (cell[k] for k in ("N", "S", "D", "I"))
            wrr = 100.0 * (n - s - d) / n
            wer_i2 = 100.0 * (s + d + 2 * i) / n
            options.append((wrr, -wer_i2, level))
        profile[snr] = max(options)[2]

    weighted_rows = []
    profile_rows = []
    for evaluation_set in ("all8", "method_trimmed7", "paired7_raw_exclusion"):
        per_method = methods
        for method in per_method:
            cells = [bucket(method, snr, evaluation_set) for snr in WEIGHTS]
            result = weighted_summary(cells)
            weighted_rows.append({
                "evaluation_set": evaluation_set,
                "method": method,
                "weighted_WRR_pct": result["weighted_WRR_pct"],
                "weighted_WER_pct": result["weighted_WER_pct"],
                "snr_weights": ";".join(f"{snr}:{weight}" for snr, weight in WEIGHTS.items()),
                "profile_levels": "",
            })

        soft_cells = [bucket(f"Soft spectral level {profile[snr]}", snr, evaluation_set)
                      for snr in WEIGHTS]
        legacy_cells = [bucket("7300-mapped legacy hybrid (pre-optimization)", snr, evaluation_set)
                        for snr in WEIGHTS]
        optimized_cells = [bucket(optimized_method, snr, evaluation_set) for snr in WEIGHTS]
        soft_weighted = weighted_summary(soft_cells)
        legacy_weighted = weighted_summary(legacy_cells)
        optimized_weighted = weighted_summary(optimized_cells)
        profile_label = "Post-hoc SNR-mapped soft profile"
        weighted_rows.append({
            "evaluation_set": evaluation_set,
            "method": profile_label,
            "weighted_WRR_pct": soft_weighted["weighted_WRR_pct"],
            "weighted_WER_pct": soft_weighted["weighted_WER_pct"],
            "snr_weights": ";".join(f"{snr}:{weight}" for snr, weight in WEIGHTS.items()),
            "profile_levels": ";".join(f"{snr}:{profile[snr]}" for snr in WEIGHTS),
        })
        for snr, soft_cell, legacy_cell, optimized_cell in zip(WEIGHTS, soft_cells, legacy_cells, optimized_cells):
            soft_counts = {k: soft_cell[k] for k in ("N", "S", "D", "I")}
            legacy_counts = {k: legacy_cell[k] for k in ("N", "S", "D", "I")}
            optimized_counts = {k: optimized_cell[k] for k in ("N", "S", "D", "I")}
            optimized_observation = next(r for r in observations
                                         if r["method"] == optimized_method and int(r["snr_db"]) == snr)
            profile_rows.append({
                "evaluation_set": evaluation_set,
                "snr_db": snr,
                "soft_level": profile[snr],
                **{f"soft_{k}": v for k, v in soft_counts.items()},
                "soft_WRR_pct": 100.0 * (soft_counts["N"] - soft_counts["S"] - soft_counts["D"]) / soft_counts["N"],
                "soft_WER_pct": 100.0 * (soft_counts["S"] + soft_counts["D"] + soft_counts["I"]) / soft_counts["N"],
                "soft_WER_i2_pct": 100.0 * (soft_counts["S"] + soft_counts["D"] + 2 * soft_counts["I"]) / soft_counts["N"],
                "legacy_profile_level": next(int(r["legacy_profile_level"]) for r in observations
                                               if r["method"].startswith("7300-mapped") and int(r["snr_db"]) == snr),
                **{f"legacy_{k}": v for k, v in legacy_counts.items()},
                "legacy_WRR_pct": 100.0 * (legacy_counts["N"] - legacy_counts["S"] - legacy_counts["D"]) / legacy_counts["N"],
                "legacy_WER_pct": 100.0 * (legacy_counts["S"] + legacy_counts["D"] + legacy_counts["I"]) / legacy_counts["N"],
                "legacy_WER_i2_pct": 100.0 * (legacy_counts["S"] + legacy_counts["D"] + 2 * legacy_counts["I"]) / legacy_counts["N"],
                "optimized_profile_level": optimized_observation["optimized_profile_level"],
                "optimized_power": optimized_observation["optimized_power"],
                **{f"optimized_{k}": v for k, v in optimized_counts.items()},
                "optimized_WRR_pct": 100.0 * (optimized_counts["N"] - optimized_counts["S"] - optimized_counts["D"]) / optimized_counts["N"],
                "optimized_WER_pct": 100.0 * (optimized_counts["S"] + optimized_counts["D"] + optimized_counts["I"]) / optimized_counts["N"],
                "optimized_WER_i2_pct": 100.0 * (optimized_counts["S"] + optimized_counts["D"] + 2 * optimized_counts["I"]) / optimized_counts["N"],
                "weighted_WRR_pct": "", "weighted_WER_pct": "",
                "legacy_weighted_WRR_pct": "", "legacy_weighted_WER_pct": "",
                "optimized_weighted_WRR_pct": "", "optimized_weighted_WER_pct": "",
            })
        profile_rows.append({
            "evaluation_set": evaluation_set,
            "snr_db": "WEIGHTED",
            "soft_level": ";".join(str(profile[snr]) for snr in WEIGHTS),
            "weighted_WRR_pct": soft_weighted["weighted_WRR_pct"],
            "weighted_WER_pct": soft_weighted["weighted_WER_pct"],
            "legacy_weighted_WRR_pct": legacy_weighted["weighted_WRR_pct"],
            "legacy_weighted_WER_pct": legacy_weighted["weighted_WER_pct"],
            "optimized_weighted_WRR_pct": optimized_weighted["weighted_WRR_pct"],
            "optimized_weighted_WER_pct": optimized_weighted["weighted_WER_pct"],
        })

    write_csv(WEIGHTED, weighted_rows)
    write_csv(PROFILE, profile_rows)


def frame_burstiness(x, frame=800):
    x = np.asarray(x, dtype=np.float64)
    nframes = len(x) // frame
    if nframes < 2:
        return None
    rms = np.sqrt(np.mean(x[:nframes * frame].reshape(nframes, frame) ** 2, axis=1) + 1e-30)
    p50, p95 = np.percentile(rms, [50, 95])
    return float(20 * np.log10(max(p95, 1e-15) / max(p50, 1e-15)))


def run_noise_diagnostics(cases, model, cache, node, profile):
    del model, cache  # no ASR is run on the secondary speech-free diagnostic
    out_rows = []
    for case in cases:
        s, noise = mixture(case, 0, SEED)
        zero = np.zeros_like(s)
        cfg = choose_legacy_profile(profile, 0)
        zs, zn, p = features(zero, noise)
        ds, _ = adaptive(p, "hybrid")
        _, legacy_noise = legacy_apply(zero, noise, cfg, (zs, zn, p, ds))
        noise_inputs = {"Raw / NR off": noise, "7300-mapped legacy hybrid (pre-optimization)": legacy_noise}
        app, _ = app_outputs(noise, f"noise_{case['speaker']}_0", node)
        for level, output48 in app.items():
            output8 = sig.resample_poly(output48, 1, 6).astype(np.float32)
            noise_inputs[f"Soft spectral level {level}"] = output8
        for method, y in noise_inputs.items():
            y = np.asarray(y, dtype=np.float32)
            attenuation = 10 * np.log10((np.mean(noise.astype(np.float64) ** 2) + 1e-30) /
                                        (np.mean(y.astype(np.float64) ** 2) + 1e-30))
            out_rows.append({
                "case_id": case["id"], "speaker": case["speaker"],
                "nominal_snr_db": 0, "noise_seed": SEED, "method": method,
                "profile_level": cfg["level"] if method.startswith("7300-mapped") else "",
                "noise_input_sha256": sha(float_bytes(noise)),
                "noise_output_sha256": sha(float_bytes(y)),
                "noise_attenuation_db": float(attenuation),
                "burstiness_p95_to_p50_db_100ms": frame_burstiness(y),
            })
        print(f"noise-only diagnostic: speaker {case['speaker']}", flush=True)
    write_csv(NOISE_RESULTS, out_rows)
    return out_rows


def main():
    global ASR_ID
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_DATASETS_OFFLINE"] = "1"

    from faster_whisper import WhisperModel
    import faster_whisper
    import ctranslate2

    expected_hashes = {
        "model.bin": "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef",
        "tokenizer.json": "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df",
    }
    actual_hashes = {name: sha((ASR_ROOT / name).read_bytes()) for name in expected_hashes}
    if actual_hashes != expected_hashes:
        raise RuntimeError(f"ASR model hash mismatch: {actual_hashes}")
    ASR_ID.update({
        "faster_whisper": faster_whisper.__version__,
        "ctranslate2": ctranslate2.__version__,
        "numpy": np.__version__, "scipy": scipy.__version__,
        "model_sha256": actual_hashes["model.bin"],
        "tokenizer_sha256": actual_hashes["tokenizer.json"],
        "device": "cpu", "compute_type": "int8", "beam_size": 2,
        "temperature": 0, "language": "en", "vad_filter": False,
        "condition_on_previous_text": False, "sample_rate_hz": 16000,
        "source_audio_sample_rate_hz": 8000,
        "resampling": "scipy.signal.resample_poly",
    })
    if ctranslate2.__version__ != "4.8.4":
        print(f"protocol runtime note: Git specifies CTranslate2 4.8.4; running {ctranslate2.__version__}", flush=True)

    cases = build_cases(DATA_ROOT, "test", 8)
    speakers = [str(c["speaker"]) for c in cases]
    if len(cases) != 8 or len(set(speakers)) != 8:
        raise RuntimeError(f"protocol requires 8 independent speakers; got {speakers}")
    profile = json.loads((LEGACY / "previous_profile.json").read_text())
    optimized_profile = json.loads((HERE / "optimized_7300_profile.json").read_text())
    node = get_node()
    model = WhisperModel(str(ASR_ROOT), device="cpu", compute_type="int8", cpu_threads=3,
                         num_workers=1, local_files_only=True)

    def transcribe(audio16):
        segments, _ = model.transcribe(
            audio16, language="en", beam_size=2, temperature=0,
            condition_on_previous_text=False, vad_filter=False,
        )
        return " ".join(segment.text for segment in segments)

    ASR_ID = {
        "model_sha256": actual_hashes["model.bin"],
        "tokenizer_sha256": actual_hashes["tokenizer.json"],
        "faster_whisper": faster_whisper.__version__,
        "ctranslate2": ctranslate2.__version__,
        "compute_type": "int8", "beam_size": 2, "temperature": 0,
        "language": "en", "vad_filter": False,
        "condition_on_previous_text": False, "sample_rate_hz": 16000,
    }
    cache = Cache(ASR_CACHE, ASR_ID, transcribe)
    observations = load_rows(OBSERVATIONS)
    done = {(r["case_id"], int(r["snr_db"]), r["method"]) for r in observations}
    cases_manifest = [{k: (v.tolist() if isinstance(v, np.ndarray) else v)
                       for k, v in case.items() if k != "clean"} for case in cases]
    mapping = {str(level): strength_for_level(level) for level in LEVELS}

    manifest = {
        "date": "2026-12-12",
        "git_repository": "mbiehl66/SSB-Lab",
        "git_branch": "comparison/spectral-mask-dpdf8-7300-20261212",
        "protocol": {
            "source": "docs/ASR_EVALUATION_PROTOCOL.md",
            "effective_date": "2026-11-08", "snr_db": SNRS,
            "weighted_metric_source": "evaluation/ssb-v1/weighted_metrics.py",
            "weighted_metric_source_sha256": "7810cb0c0a7818e3062acaeb464f9095e0837422",
            "weighted_snr_weights": {str(k): v for k, v in WEIGHTS.items()},
            "grid_note": "The prose protocol lists four primary SNRs; the v2 weighted helper requires -10, -5, 0, +5, and +10 dB. This comparison includes +10 dB to calculate the complete weighted metric.",
            "qsb": False, "speakers": speakers, "cases": cases_manifest,
            "noise_seed": SEED, "primary_metric": "WRR = 100*(N-S-D)/N",
            "secondary_metrics": ["WER", "S/D/I", "WER_i2", "noise-only attenuation", "noise-only burstiness"],
            "selection": "all8, per-method worst-WER trimmed7, strict paired7 using raw worst-WER exclusion per bucket",
            "trim_tie_rule": "highest WER; lexicographically first case_id",
            "scoring_window": "process the full passage including context, then send only samples from case.offset onward to ASR",
        },
        "local_inputs": {
            "libri_speech_archives_root": str(DATA_ROOT),
            "offline_asr_model_root": str(ASR_ROOT),
            "override_environment_variables": ["SSB_EVAL_DATA", "SSB_ASR_MODEL"],
        },
        "app_soft_spectral": {
            "source_worklet": "live_worklet.js",
            "sample_rate_hz": 48000, "frame_size_samples": 2048,
            "output_delay_removed_samples": 2048, "processed_mix": WET,
            "front_end": "blanker, bandpass, notch, and gate disabled",
            "level_match": True,
            "levels": mapping, "default_level": 3,
        },
        "legacy_7300_mapped_filter": {
            "label": "7300-mapped legacy hybrid (pre-optimization)",
            "source_archive": "experiments/hybrid-anchor-calibration-20261212/complete_local_archive.zip",
            "source_code": "legacy_reference/",
            "profile": "legacy_reference/previous_profile.json",
            "estimator": "six-block causal subwindow-minima hybrid PSD; scale=2.5, threshold=2.5",
            "nearest_profile_dial_level_by_nominal_snr": {
                str(snr): choose_legacy_profile(profile, snr)["level"] for snr in SNRS
            },
            "physical_ic7300_measured": False,
        },
        "optimized_7300_development_profile": {
            "label": "7300 optimized development profile",
            "source_archive": "experiments/hybrid-anchor-calibration-20261212/complete_local_archive.zip",
            "source_profile": "experiments/hybrid-anchor-calibration-20261212/profile.json",
            "local_profile_copy": "optimized_7300_profile.json",
            "source_profile_git_blob_sha": "8278472f4e7f8ef050c7857ac47b28d1c25cec64",
            "local_profile_sha256": sha((HERE / "optimized_7300_profile.json").read_bytes()),
            "status": optimized_profile.get("status"),
            "anchor_snr_db": optimized_profile.get("anchors"),
            "anchor_dial_levels": optimized_profile.get("anchor_levels"),
            "anchor_powers": optimized_profile.get("anchor_powers"),
            "nearest_profile_dial_level_by_nominal_snr": {
                str(snr): choose_legacy_profile(optimized_profile, snr)["level"] for snr in SNRS
            },
            "profile_power_by_nominal_snr": {
                str(snr): choose_legacy_profile(optimized_profile, snr)["power"] for snr in SNRS
            },
            "estimator": "development calibration six-block hybrid PSD estimator; blocks=6, scale=2.5, threshold=2.5",
            "physical_ic7300_measured": False,
        },
        "dpdfnet8": {
            "direct_score": "not run",
            "app_model": "app/SSB_Speech_Lab_v4_2_0/ssb/suppression/neural/models/dpdfnet8_ssb_step1000.onnx",
            "app_model_sha256": "cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37",
            "native_checkpoint_found_in_git_tree": False,
            "reason": "The prior ONNX Runtime call was blocked after an unverified external telemetry request; no native DPDFNet-8 checkpoint was present in the inspected Git tree. No ONNX Runtime or alternate runtime was used in this run.",
        },
        "asr": ASR_ID,
        "software": {"python": sys.version.split()[0], "node": subprocess.run([node, "--version"], check=True, capture_output=True, text=True).stdout.strip()},
        "artifacts": {
            "per_clip": "per_clip_results.jsonl", "summary": "summary.csv",
            "exclusions": "exclusions.csv", "asr_cache": "asr_cache.jsonl",
            "noise_only": "noise_only_diagnostics.csv",
            "weighted_wrr": "weighted_wrr.csv",
            "snr_mapped_profile": "snr_mapped_soft_profile.csv",
            "weighted_metric_helper": "weighted_metrics.py",
            "optimized_7300_profile": "optimized_7300_profile.json",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")

    start_time = time.time()
    for case in cases:
        for snr in SNRS:
            needed = ["Raw / NR off", "7300-mapped legacy hybrid (pre-optimization)",
                      "7300 optimized development profile"] + [f"Soft spectral level {l}" for l in LEVELS]
            missing = [m for m in needed if (case["id"], snr, m) not in done]
            if not missing:
                continue
            s, n = mixture(case, snr, SEED)
            x = np.ascontiguousarray(s + n, dtype=np.float32)
            measured = measured_snr(s, n, int(case["offset"]))
            mix_sha = sha(float_bytes(x))
            profile_level = choose_legacy_profile(profile, snr)
            outputs8 = {"Raw / NR off": x}

            if "7300-mapped legacy hybrid (pre-optimization)" in missing:
                zs, zn, p = features(s, n)
                ds, _ = adaptive(p, "hybrid")
                speech_out, noise_out = legacy_apply(
                    s, n, profile_level, (zs, zn, p, ds)
                )
                outputs8["7300-mapped legacy hybrid (pre-optimization)"] = speech_out + noise_out

            optimized_method = "7300 optimized development profile"
            optimized_profile_level = choose_legacy_profile(optimized_profile, snr)
            if optimized_method in missing:
                zs, zn, p = features(s, n)
                ds = psd_estimate(p, kind="hybrid", blocks=6, scale=2.5, threshold=2.5)
                speech_out, noise_out = legacy_apply(s, n, optimized_profile_level, (zs, zn, p, ds))
                outputs8[optimized_method] = speech_out + noise_out

            soft_methods = [m for m in missing if m.startswith("Soft spectral level ")]
            if soft_methods:
                key = f"mix_{case['speaker']}_{snr}"
                app, node_stdout = app_outputs(x, key, node)
                for level, output48 in app.items():
                    method = f"Soft spectral level {level}"
                    if method in soft_methods:
                        outputs8[method] = output48
            else:
                node_stdout = ""

            for method in missing:
                if method not in outputs8:
                    continue
                source_rate = 48000 if method.startswith("Soft spectral") else 8000
                score_start = int(case["offset"]) * source_rate // 8000
                scored_signal = outputs8[method][score_start:]
                asr_audio = resample16(scored_signal, source_rate)
                scored, cache_key, cache_hit = score_parts(case["ref"], asr_audio, cache)
                row = {
                    "case_id": case["id"], "speaker": case["speaker"],
                    "source_clip": case["clip"], "source_sha256": case["source_sha256"],
                    "reference_text": case["ref"], "method": method,
                    "snr_db": snr, "nominal_snr_db": snr,
                    "measured_snr_db": measured, "noise_seed": SEED,
                    "mixture_sha256_8khz_f32": mix_sha,
                    "output_sha256_16khz_f32": sha(float_bytes(asr_audio)),
                    "output_samples_16khz": len(asr_audio),
                    "wet_mix": WET if method.startswith("Soft spectral") else (1.0 if method.startswith("7300") else 0.0),
                    "soft_level": int(method.rsplit(" ", 1)[1]) if method.startswith("Soft spectral") else "",
                    "soft_strength": mapping[str(int(method.rsplit(" ", 1)[1]))] if method.startswith("Soft spectral") else "",
                    "legacy_profile_level": profile_level["level"] if method == "7300-mapped legacy hybrid (pre-optimization)" else "",
                    "legacy_calibration_snr_db": profile_level["calibration_snr"] if method == "7300-mapped legacy hybrid (pre-optimization)" else "",
                    "legacy_power": profile_level["power"] if method == "7300-mapped legacy hybrid (pre-optimization)" else "",
                    "optimized_profile_level": optimized_profile_level["level"] if method == optimized_method else "",
                    "optimized_calibration_snr_db": optimized_profile_level["calibration_snr"] if method == optimized_method else "",
                    "optimized_power": optimized_profile_level["power"] if method == optimized_method else "",
                    "asr_cache_key": cache_key, "asr_cache_hit": cache_hit,
                    "hypothesis": scored["hyp"], "N": scored["N"],
                    "S": scored["S"], "D": scored["D"], "I": scored["I"],
                    "WRR_pct": 100.0 * (scored["N"] - scored["S"] - scored["D"]) / scored["N"],
                    "WER_pct": 100.0 * (scored["S"] + scored["D"] + scored["I"]) / scored["N"],
                    "WER_i2_pct": 100.0 * (scored["S"] + scored["D"] + 2 * scored["I"]) / scored["N"],
                }
                append_jsonl(OBSERVATIONS, row)
                observations.append(row)
                done.add((case["id"], snr, method))
                print(f"{len(observations):4d}  {snr:+3d} dB  {case['speaker']:>4}  {method:<48}  WRR {row['WRR_pct']:6.2f}%  WER {row['WER_pct']:7.2f}%  cache={cache_hit}", flush=True)
            summaries, exclusions = summarize(observations)
            write_csv(SUMMARY, summaries)
            write_csv(EXCLUSIONS, exclusions)

    if not NOISE_RESULTS.exists():
        noise_rows = run_noise_diagnostics(cases, model, cache, node, profile)
    else:
        noise_rows = list(csv.DictReader(NOISE_RESULTS.open(encoding="utf-8")))
    summaries, exclusions = summarize(observations)
    write_csv(SUMMARY, summaries)
    write_csv(EXCLUSIONS, exclusions)
    weighted_outputs(observations, exclusions)
    manifest["run_status"] = {
        "completed_methods": sorted({r["method"] for r in observations}),
        "scored_observations": len(observations),
        "noise_diagnostic_rows": len(noise_rows),
        "elapsed_seconds": round(time.time() - start_time, 2),
        "dpdfnet8_scored": False,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"DONE: {len(observations)} scored rows; elapsed {time.time() - start_time:.1f}s", flush=True)


ASR_ID = {}


if __name__ == "__main__":
    main()
