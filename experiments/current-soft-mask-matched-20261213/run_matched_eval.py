from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import os
# Keep ONNX Runtime's Microsoft 1DS uploader disabled before any model imports.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import scipy
from scipy import signal as sig
import soundfile as sf  # imported by protocol module
from faster_whisper import WhisperModel
import ctranslate2
import dpdfnet
import onnxruntime

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
OUT = HERE
DATA = ROOT / "workbench/data"
MODEL_PATH = ROOT / "workbench/model/dpdfnet8_ssb_step1000.onnx"
ASR_PATH = ROOT / "workbench/asr"
NODE_ADAPTER = HERE / "softmask_adapter.cjs"
NODE_SOURCE = ROOT / "workbench/workbench/live_current.js"
DPDF_SOURCE = ROOT / "workbench/workbench/neural_stream.py"
PROTOCOL_DIR = ROOT / "workbench/evaluation/ssb-v1"
ASR_CACHE = OUT / "asr_cache.jsonl"
OBSERVATIONS = OUT / "observations.jsonl"

sys.path.insert(0, str(PROTOCOL_DIR))
import eval_lib
from weighted_metrics import weighted_summary, WEIGHTS

ASR_ID = {
    "model_sha256": "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef",
    "tokenizer_sha256": "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df",
    "faster_whisper": "1.2.1",
    "ctranslate2": "4.8.4",
    "beam": 2,
    "temperature": 0,
    "vad": False,
    "previous_text": False,
    "sample_rate": 16000,
    "resampling": "scipy resample_poly 2:1",
    "language": "en",
    "compute_type": "int8",
}
METHODS = {
    "NR off": None,
    "Prior app init · spectral .30": "prior-startup",
    "Prior app ladder L4 · compound": "prior-compound-l4",
    "Soft mask · app default L3": "softmask-l3",
    "DPDFNet-8 · SSB step 1000": "dpdf8",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cache_key(audio: np.ndarray, reference: str) -> str:
    arr = np.ascontiguousarray(audio, dtype="<f4")
    suffix = json.dumps([ASR_ID, reference, "word-regex-v1"], sort_keys=True).encode()
    return sha256(arr.tobytes() + suffix)


def transcribe(audio: np.ndarray, model: WhisperModel) -> str:
    audio16 = sig.resample_poly(np.asarray(audio, dtype=np.float32), 2, 1)
    segments, _ = model.transcribe(
        audio16,
        language="en",
        beam_size=2,
        temperature=0,
        condition_on_previous_text=False,
        vad_filter=False,
    )
    return " ".join(segment.text for segment in segments)


def run_worklet(audio8: np.ndarray, mode: str, offset: int) -> tuple[np.ndarray, float]:
    started = time.time()
    input48 = sig.resample_poly(audio8, 6, 1).astype(np.float32)
    input_path = OUT / ".worklet_input.f32"
    output_path = OUT / ".worklet_output.f32"
    input_path.write_bytes(np.asarray(input48, dtype="<f4").tobytes())
    proc = subprocess.run(
        ["node", str(NODE_ADAPTER), mode, str(input_path), str(output_path)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    y48 = np.fromfile(output_path, dtype="<f4")
    if len(y48) != len(input48) or not np.isfinite(y48).all():
        raise RuntimeError(f"Invalid worklet output ({len(y48)} vs {len(input48)} samples): {proc.stdout} {proc.stderr}")
    y8 = sig.resample_poly(y48, 1, 6).astype(np.float32)
    if len(y8) != len(audio8):
        raise RuntimeError(f"Resampled worklet output length changed: {len(y8)} vs {len(audio8)}")
    return y8, time.time() - started


def run_dpdf(audio8: np.ndarray) -> tuple[np.ndarray, float]:
    started = time.time()
    spec = importlib.util.spec_from_file_location("ssb_neural_stream", DPDF_SOURCE)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    stream = module.StatefulDpdfStream("dpdfnet8", str(MODEL_PATH))
    input48 = sig.resample_poly(audio8, 6, 1).astype(np.float32)
    packets = []
    for start in range(0, len(input48), 960):
        packet = np.zeros(960, dtype=np.float32)
        block = input48[start:start + 960]
        packet[:len(block)] = block
        packets.append(stream.process(packet))
    # One zero packet releases the model's final buffered 10 ms. The two
    # 255-tap 48 kHz FIR stages have a combined 254-sample group delay.
    packets.append(stream.process(np.zeros(960, dtype=np.float32)))
    stream.close()
    raw = np.concatenate(packets).astype(np.float32)
    delay = 254
    if len(raw) < delay + len(input48):
        raise RuntimeError(f"DPDF stream did not flush enough output: {len(raw)} samples")
    aligned48 = raw[delay:delay + len(input48)]
    y8 = sig.resample_poly(aligned48, 1, 6).astype(np.float32)
    if len(y8) != len(audio8) or not np.isfinite(y8).all():
        raise RuntimeError(f"Invalid DPDF output length or values: {len(y8)} vs {len(audio8)}")
    return y8, time.time() - started


def ensure_cache_rows() -> eval_lib.Cache:
    baseline = PROTOCOL_DIR / "baseline_cache.jsonl"
    if not ASR_CACHE.exists():
        ASR_CACHE.write_bytes(baseline.read_bytes())
    return eval_lib.Cache(ASR_CACHE, ASR_ID, lambda a: "")


def main() -> None:
    expected = json.loads((PROTOCOL_DIR / "protocol.json").read_text())
    cases = eval_lib.build_cases(DATA, "test", 4)
    assert len(cases) == 4
    for actual, recorded in zip(cases, expected["cases"]):
        assert actual["id"] == recorded["id"]
        assert actual["speaker"] == recorded["speaker"]
        assert actual["ref"] == recorded["ref"]
        assert actual["source_sha256"] == recorded["source_sha256"]
        assert actual["offset"] == recorded["offset"] == 80000

    model_bytes = (ASR_PATH / "model.bin").read_bytes()
    tokenizer_bytes = (ASR_PATH / "tokenizer.json").read_bytes()
    assert sha256(model_bytes) == ASR_ID["model_sha256"]
    assert sha256(tokenizer_bytes) == ASR_ID["tokenizer_sha256"]
    assert ctranslate2.__version__ == ASR_ID["ctranslate2"]

    cache = ensure_cache_rows()
    raw_keys = []
    for snr in (-10, -5, 0, 5, 10):
        for case in cases:
            speech, noise = eval_lib.mixture(case, snr, 0)
            offset = case["offset"]
            raw = (speech + noise).astype(np.float32)
            scored = np.ascontiguousarray(raw[offset:], dtype="<f4")
            key = cache_key(scored, case["ref"])
            if key not in cache.rows:
                raise RuntimeError(f"NR-off cache miss at {case['id']} {snr} dB; refusing a mixed-version baseline")
            raw_keys.append(key)
    if len(raw_keys) != 20 or len(set(raw_keys)) != 20:
        raise RuntimeError("Expected 20 unique NR-off baseline cache hits")

    model = WhisperModel(
        str(ASR_PATH),
        device="cpu",
        compute_type="int8",
        cpu_threads=3,
        local_files_only=True,
    )
    cache.transcribe = lambda a: transcribe(a, model)
    existing = set()
    if OBSERVATIONS.exists():
        existing = {(r["method"], r["case"], r["snr"]) for r in (json.loads(line) for line in OBSERVATIONS.read_text().splitlines())}
    rows: list[dict] = []
    if OBSERVATIONS.exists():
        rows = [json.loads(line) for line in OBSERVATIONS.read_text().splitlines()]

    for snr in (-10, -5, 0, 5, 10):
        for case in cases:
            speech, noise = eval_lib.mixture(case, snr, 0)
            offset = case["offset"]
            mixture = (speech + noise).astype(np.float32)
            measured_snr = 10 * np.log10(np.mean(speech[offset:] ** 2) / np.mean(noise[offset:] ** 2))
            for method, mode in METHODS.items():
                key = (method, case["id"], snr)
                if key in existing:
                    continue
                t0 = time.time()
                if mode is None:
                    processed = mixture
                    processing_s = 0.0
                elif mode == "dpdf8":
                    processed, processing_s = run_dpdf(mixture)
                else:
                    processed, processing_s = run_worklet(mixture, mode, offset)
                scored = np.ascontiguousarray(processed[offset:], dtype="<f4")
                result_key = cache_key(scored, case["ref"])
                was_cached = result_key in cache.rows
                counts = cache.score(scored, case["ref"])
                row = {
                    "method": method,
                    "case": case["id"],
                    "speaker": case["speaker"],
                    "snr": snr,
                    "seed": 0,
                    "nominal_snr_db": snr,
                    "measured_snr_db": float(measured_snr),
                    "reference": case["ref"],
                    "mixture_sha256": sha256(np.ascontiguousarray(mixture, dtype="<f4").tobytes()),
                    "scored_audio_sha256": sha256(scored.tobytes()),
                    "source_sha256": case["source_sha256"],
                    "asr_cache_key": result_key,
                    "cache_hit": was_cached,
                    "processing_seconds": processing_s,
                    "elapsed_seconds": time.time() - t0,
                    **counts,
                }
                with OBSERVATIONS.open("a") as f:
                    f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
                rows.append(row)
                existing.add(key)
                print(f"{method} | {snr:+} dB | {case['speaker']} | WRR {100*(counts['N']-counts['S']-counts['D'])/counts['N']:.1f} | cache {was_cached}", flush=True)
                write_summary(rows)

    model = None
    write_summary(rows)


def write_summary(rows: list[dict]) -> None:
    per_snr = []
    for method in METHODS:
        for snr in (-10, -5, 0, 5, 10):
            subset = [r for r in rows if r["method"] == method and r["snr"] == snr]
            if len(subset) != 4:
                continue
            n = sum(r["N"] for r in subset)
            s = sum(r["S"] for r in subset)
            d = sum(r["D"] for r in subset)
            i = sum(r["I"] for r in subset)
            per_snr.append({
                "method": method,
                "snr": snr,
                "clips": len(subset),
                "N": n,
                "S": s,
                "D": d,
                "I": i,
                "WRR_pct": 100 * (n - s - d) / n,
                "WER_pct": 100 * (s + d + i) / n,
            })
    if per_snr:
        with (OUT / "summary_per_snr.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(per_snr[0]))
            writer.writeheader()
            writer.writerows(per_snr)
    weighted = []
    for method in METHODS:
        items = [r for r in per_snr if r["method"] == method]
        if len(items) != len(WEIGHTS):
            continue
        score = weighted_summary(items)
        weighted.append({"method": method, **score})
    if weighted:
        with (OUT / "summary_weighted_v2.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(weighted[0]))
            writer.writeheader()
            writer.writerows(weighted)


if __name__ == "__main__":
    main()
