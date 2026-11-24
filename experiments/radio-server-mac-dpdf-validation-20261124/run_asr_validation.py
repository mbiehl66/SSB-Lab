#!/usr/bin/env python3
"""Compare DPDFNet output with clean test speech and a real SSB recording.

The LibriSpeech subset has human references. The user-provided radio sample
does not, so its raw-audio transcript is used only as a labeled pseudo-reference.
Audio copies and processed waveforms are temporary; only text/metrics are saved.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sys
import tempfile
import time

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


RATE = 48000
BLOCK = 256


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def librispeech_subset(root, speaker_count):
    paths = sorted(root.glob("*/*/*.flac"))
    speakers = {}
    for path in paths:
        speaker = path.parent.parent.name
        duration = sf.info(path).duration
        if 4 <= duration <= 12:
            speakers.setdefault(speaker, []).append(path)
    names = sorted(speakers)
    if len(names) < speaker_count:
        raise ValueError(f"Need {speaker_count} eligible speakers, found {len(names)}")
    # Evenly sample the sorted test-clean speaker list, not a hand-picked speaker.
    indexes = [round(i * (len(names) - 1) / (speaker_count - 1))
               for i in range(speaker_count)] if speaker_count > 1 else [len(names) // 2]
    selected = [speakers[names[i]][0] for i in indexes]
    rows = []
    for path in selected:
        transcript_file = path.parent / f"{path.parent.parent.name}-{path.parent.name}.trans.txt"
        utterance_id = path.stem
        transcript = None
        for line in transcript_file.read_text().splitlines():
            key, _, value = line.partition(" ")
            if key == utterance_id:
                transcript = value
                break
        if not transcript:
            raise FileNotFoundError(f"Reference transcript missing for {utterance_id}")
        rows.append({"clip_id": utterance_id, "speaker_id": path.parent.parent.name,
                     "path": path, "reference": transcript})
    return rows


def load_48k(path, limit_seconds=None):
    samples, rate = sf.read(str(path), dtype="float32", always_2d=True)
    samples = samples[:, 0]
    if limit_seconds is not None:
        samples = samples[:round(limit_seconds * rate)]
    if rate != RATE:
        samples = resample_poly(samples, RATE, int(rate)).astype(np.float32)
    return np.asarray(samples, dtype=np.float32)


def run_pipeline(samples, pipeline, pace=True):
    """Process one utterance in 256-sample live-paced blocks and flush its tail."""
    pipeline.reset()
    out = []
    deadline = time.monotonic()

    def feed(block, keep):
        nonlocal deadline
        result = pipeline.process(block)
        if result.shape != block.shape:
            raise RuntimeError(f"Invalid processed shape: {result.shape} != {block.shape}")
        if keep:
            out.append(result.copy())
        deadline += len(block) / RATE
        if pace:
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)

    for start in range(0, len(samples), BLOCK):
        feed(samples[start:start + BLOCK], True)
    # Give the asynchronous DPDF/VAD workers one short paced tail to finish
    # packets which arrived at the end of the scored waveform.
    for _ in range(math.ceil(0.12 * RATE / BLOCK)):
        feed(np.zeros(BLOCK, dtype=np.float32), False)
    return np.concatenate(out)[:len(samples)]


def write_asr_wav(path, samples):
    # Audio passed to Whisper is rate-matched, mono, and peak-safe PCM16.
    x = resample_poly(samples, 1, 3).astype(np.float32)
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if peak > 0.99:
        x *= 0.99 / peak
    sf.write(path, x, 16000, subtype="PCM_16")


def transcribe(model, path):
    segments, _ = model.transcribe(str(path), language="en", task="transcribe",
                                  beam_size=5, temperature=0,
                                  condition_on_previous_text=False, vad_filter=False)
    return " ".join(segment.text.strip() for segment in segments).strip()


def score(reference, hypothesis):
    from asr_pipeline import score as score_text
    return score_text(reference, hypothesis)


def paired_bootstrap_summary(rows, replicates=50000, seed=1337):
    """Resample independent speaker clusters (one clip per speaker)."""
    rng = random.Random(seed)
    n = len(rows)
    if not n:
        return {}
    values = []
    for _ in range(replicates):
        sample = [rows[rng.randrange(n)] for _ in range(n)]
        words = sum(row['raw']['n_ref_words'] for row in sample)
        raw_edits = sum(row['raw']['n_edits'] for row in sample)
        dpdf_edits = sum(row['dpdf']['n_edits'] for row in sample)
        values.append(100 * (dpdf_edits - raw_edits) / words if words else 0.0)
    values.sort()
    raw_wer = [row['raw']['wer_pct'] for row in rows]
    dpdf_wer = [row['dpdf']['wer_pct'] for row in rows]
    return {
        'method': 'paired speaker-cluster bootstrap of pooled WER difference; percentile nearest-rank interval',
        'clusters': n,
        'replicates': replicates,
        'seed': seed,
        'improved_clips': sum(b < a for a, b in zip(raw_wer, dpdf_wer)),
        'unchanged_clips': sum(b == a for a, b in zip(raw_wer, dpdf_wer)),
        'worsened_clips': sum(b > a for a, b in zip(raw_wer, dpdf_wer)),
        'dpdf_minus_raw_wer_pp_ci95': [values[math.ceil(.025 * replicates) - 1],
                                         values[math.ceil(.975 * replicates) - 1]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--librispeech", required=True, type=Path,
                        help="LibriSpeech test-clean/test-clean directory")
    parser.add_argument("--radio-sample", required=True, type=Path,
                        help="English SSB radio sample (untranscribed)")
    parser.add_argument("--radio-seconds", type=float, default=30.0)
    parser.add_argument("--speakers", type=int, default=12)
    parser.add_argument("--asr-model", required=True, type=Path,
                        help="Local faster-whisper CTranslate2 model directory")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    sys.path.insert(0, str(args.app.resolve()))
    asr_dir = Path(__file__).resolve().parents[2] / "tools" / "asr-evaluation"
    sys.path.insert(0, str(asr_dir))
    from faster_whisper import WhisperModel
    from ssb.radio_server.dsp import Receiver
    from ssb.radio_server.legacy import LegacyPipeline

    config = json.loads(args.config.read_text())
    selected = librispeech_subset(args.librispeech, args.speakers)
    rows = []
    work = Path(tempfile.mkdtemp(prefix="ssb-dpdf-asr-", dir="/private/tmp"))
    model = WhisperModel(str(args.asr_model.resolve()), device="cpu", compute_type="int8")
    pipeline = LegacyPipeline(Receiver("af"), "dpdfnet", True, config)
    started = time.monotonic()
    try:
        for index, item in enumerate(selected, 1):
            clean, rate = sf.read(str(item["path"]), dtype="float32")
            if clean.ndim > 1:
                clean = clean[:, 0]
            if rate != RATE:
                clean = resample_poly(clean, RATE, int(rate)).astype(np.float32)
            enhanced = run_pipeline(np.asarray(clean, dtype=np.float32), pipeline)
            raw_wav, enhanced_wav = work / "raw.wav", work / "enhanced.wav"
            write_asr_wav(raw_wav, clean)
            write_asr_wav(enhanced_wav, enhanced)
            raw_text, enhanced_text = transcribe(model, raw_wav), transcribe(model, enhanced_wav)
            rows.append({"clip_id": item["clip_id"], "speaker_id": item["speaker_id"],
                         "reference_kind": "human_librispeech_test_clean",
                         "reference": item["reference"], "raw_asr": raw_text,
                         "dpdf_asr": enhanced_text,
                         "raw": score(item["reference"], raw_text),
                         "dpdf": score(item["reference"], enhanced_text),
                         "duration_s": round(len(clean) / RATE, 3)})
            print(f"LibriSpeech {index}/{len(selected)}: {item['clip_id']} done", flush=True)

        radio = load_48k(args.radio_sample, args.radio_seconds)
        enhanced_radio = run_pipeline(radio, pipeline)
        radio_raw_wav, radio_dpdf_wav = work / "radio_raw.wav", work / "radio_dpdf.wav"
        write_asr_wav(radio_raw_wav, radio)
        write_asr_wav(radio_dpdf_wav, enhanced_radio)
        radio_raw_text = transcribe(model, radio_raw_wav)
        radio_dpdf_text = transcribe(model, radio_dpdf_wav)
        radio_row = {"clip_id": args.radio_sample.name,
                     "source_sha256": sha256(args.radio_sample),
                     "reference_kind": "raw_audio_asr_pseudo_reference",
                     "reference": radio_raw_text, "raw_asr": radio_raw_text,
                     "dpdf_asr": radio_dpdf_text,
                     "raw": score(radio_raw_text, radio_raw_text),
                     "dpdf": score(radio_raw_text, radio_dpdf_text),
                     "duration_s": round(len(radio) / RATE, 3)}
        # The persistent output contains text and statistics only; audio remains
        # in the temporary work directory and is removed at process shutdown.
        payload = {"model": "faster-whisper base.en", "model_dir": str(args.asr_model.resolve()),
                   "model_config_sha256": sha256(args.asr_model / "config.json"),
                   "model_bin_sha256": sha256(args.asr_model / "model.bin"),
                   "compute_type": "cpu/int8", "beam_size": 5,
                   "dpdf_config": str(args.config.resolve()),
                   "dpdf_packet_ms": config["dpdf_packet_ms"],
                   "dpdf_buffer_ms": config["dpdf_buffer_ms"],
                   "dpdf_lag_samples": config["dpdf_lag_samples"],
                   "librispeech_source": str(args.librispeech.resolve()),
                   "librispeech_clips": rows, "radio_sample": radio_row,
                   "elapsed_s": round(time.monotonic() - started, 3),
                   "note": "LibriSpeech references are human transcripts. Radio sample uses the raw-audio ASR output as a pseudo-reference, not human WER."}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, indent=2) + "\n")
        summary_path = args.out.with_name("asr-pooled-summary.json")
        summary = {}
        for name in ("raw", "dpdf"):
            edits = sum(row[name]["n_edits"] for row in rows)
            words = sum(row[name]["n_ref_words"] for row in rows)
            summary[name] = {"clips": len(rows), "reference_words": words,
                             "edits": edits, "pooled_wer_pct": 100 * edits / words if words else None}
        summary["dpdf_minus_raw_wer_pp"] = summary["dpdf"]["pooled_wer_pct"] - summary["raw"]["pooled_wer_pct"]
        summary['paired_bootstrap'] = paired_bootstrap_summary(rows)
        summary["radio_sample"] = radio_row
        summary_path.write_text(json.dumps(summary, indent=2) + "\n")
        print(json.dumps(summary, indent=2), flush=True)
    finally:
        pipeline.close()
        import shutil
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
