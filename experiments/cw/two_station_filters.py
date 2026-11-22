#!/usr/bin/env python3
"""Two-station, back-and-forth CW: actual built-in DeepCW multi-decoder filtering screen.
Synthetic known-truth test; no production code modifications. Run on Python 3.11+.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt, iirnotch, lfilter

HERE = Path(__file__).resolve()
APP = HERE.parents[2] / "app" / "SSB_Speech_Lab_v4_2_0"
sys.path.insert(0, str(APP))
from ssb.digital.deepcw import DeepCwDecoder, available, PILEUP_FILTER_WIDTH_HZ

SR = 48000
WPM = 23
A_HZ = 700.0
MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.",
    "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..", "0": "-----", "1": ".----", "2": "..---",
    "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...",
    "8": "---..", "9": "----.", "/": "-..-.", "?": "..--..", ".": ".-.-.-",
}

TURNS = [("A", "CQ DE K1ABC"), ("B", "K1ABC DE K2XYZ"),
         ("A", "R R 599 K"), ("B", "RR 73")]
TRUTH = {side: " ".join(text for who, text in TURNS if who == side)
         for side in ("A", "B")}

def norm(text):
    return re.sub("[^A-Z0-9]", "", text.upper())

def edit_distance(a, b):
    previous = list(range(len(b) + 1))
    for i, ai in enumerate(a, 1):
        curr = [i]
        for j, bj in enumerate(b, 1):
            curr.append(min(curr[-1] + 1, previous[j] + 1, previous[j - 1] + (ai != bj)))
        previous = curr
    return previous[-1]

def morse_audio(text, hz):
    unit = 1.2 / WPM
    def gap(k):
        return np.zeros(round(SR * unit * k), dtype=np.float32)
    def mark(k):
        n = round(SR * unit * k)
        t = np.arange(n, dtype=np.float64) / SR
        wave = np.sin(2 * np.pi * hz * t).astype(np.float32)
        ramp = min(n // 4, round(SR * 0.005))
        if ramp:
            wave[:ramp] *= np.linspace(0, 1, ramp, dtype=np.float32)
            wave[-ramp:] *= np.linspace(1, 0, ramp, dtype=np.float32)
        return wave * 0.48
    dot, dash = mark(1), mark(3)
    parts = []
    words = text.split()
    for wi, word in enumerate(words):
        if wi:
            parts.append(gap(7))
        for ci, ch in enumerate(word):
            if ci:
                parts.append(gap(3))
            code = MORSE[ch]
            for si, c in enumerate(code):
                if si:
                    parts.append(gap(1))
                parts.append(dot if c == "." else dash)
    return np.concatenate(parts)

def make_signal(offset, snr, seed, jammer):
    chunks = [np.zeros(round(1.0 * SR), np.float32)]
    events = []
    samples = chunks[0].size
    for side, text in TURNS:
        wave = morse_audio(text, A_HZ + (offset if side == "B" else 0))
        events.append({"side": side, "text": text, "start_s": samples / SR,
                       "end_s": (samples + wave.size) / SR})
        chunks.extend((wave, np.zeros(round(1.0 * SR), np.float32)))
        samples += wave.size + round(1.0 * SR)
    chunks.append(np.zeros(round(1.4 * SR), np.float32))
    clean = np.concatenate(chunks)
    rng = np.random.default_rng(seed)
    z = rng.normal(size=clean.size).astype(np.float32)
    z = sosfilt(butter(3, (180, 1800), fs=SR, btype="bandpass", output="sos"), z).astype(np.float32)
    z /= max(float(np.sqrt(np.mean(z * z))), 1e-12)
    signal_rms = float(np.sqrt(np.mean(clean * clean)))
    raw = clean + z * signal_rms * 10 ** (-snr / 20)
    if jammer:
        ts = np.arange(raw.size) / SR
        # Independent narrowband continuous carrier; not keyed CW.
        raw = raw + (0.32 * np.sin(2 * np.pi * 1030.0 * ts)).astype(np.float32)
    return raw.astype(np.float32), events

def filter_audio(x, offset, mode):
    if mode == "raw":
        return x
    hi = A_HZ + offset
    if mode == "broad":
        return sosfilt(butter(4, (450, 1250), btype="bandpass", fs=SR,
                             output="sos"), x).astype(np.float32)
    if mode.startswith("pair30"):
        x = sosfilt(butter(4, (670, hi + 30), btype="bandpass", fs=SR,
                             output="sos"), x).astype(np.float32)
    elif mode.startswith("pair60"):
        x = sosfilt(butter(4, (640, hi + 60), btype="bandpass", fs=SR,
                             output="sos"), x).astype(np.float32)
    if "notch1030" in mode or mode == "notch1030":
        b, a = iirnotch(1030, Q=103, fs=SR)  # 10 Hz nominal full-width
        x = lfilter(b, a, x).astype(np.float32)
    if mode == "notch700":
        b, a = iirnotch(700, Q=70, fs=SR)
        x = lfilter(b, a, x).astype(np.float32)
    return x

def decode(x, offset):
    emissions = defaultdict(str)
    opened = []
    closed = []
    errors = []
    decoder = DeepCwDecoder(mode="multi", input_rate=SR,
                             lo_hz=570, hi_hz=1150,
                             on_channel_open=lambda hz: opened.append(int(hz)),
                             on_channel_close=lambda hz: closed.append(int(hz)),
                             on_channel_text=lambda hz, txt: emissions.__setitem__(
                                 int(hz), emissions[int(hz)] + txt),
                             on_status=lambda err: errors.append(str(err)))
    block_size = round(SR * 1.0)
    for end in range(block_size, len(x) + block_size, block_size):
        part = x[end - block_size:min(end, len(x))]
        if part.size:
            decoder.feed(part, 1000.0 * min(end, len(x)) / SR)
    decoder.finish()
    by_side = {"A": "", "B": ""}
    for hz, text in sorted(emissions.items()):
        side = "A" if abs(hz - A_HZ) <= abs(hz - (A_HZ + offset)) else "B"
        by_side[side] += (" " if by_side[side] else "") + text
    lengths = {side: len(norm(text)) for side, text in TRUTH.items()}
    counts = {side: edit_distance(norm(TRUTH[side]), norm(by_side[side]))
              for side in ("A", "B")}
    result = {
        "cer": sum(counts.values()) / sum(lengths.values()),
        "cer_A": counts["A"] / lengths["A"],
        "cer_B": counts["B"] / lengths["B"],
        "edits_A": counts["A"], "edits_B": counts["B"],
        "truth": TRUTH, "decoded": by_side,
        "opened_hz": opened, "closed_hz": closed,
        "station_count": len(set(
            "A" if abs(v - A_HZ) <= abs(v - (A_HZ + offset)) else "B"
            for v in opened)),
        "error": errors,
    }
    return result

def plan(pilot):
    # Same synthetic conversation and noise realization for every filter in one cell.
    offsets = [100, 150, 200, 250, 300, 400]
    snrs = [-8, 0]
    seeds = [11] if pilot else [11, 23, 43, 57, 71]
    for offset in offsets:
        for snr in snrs:
            for seed in seeds:
                for mode in ("raw", "broad", "pair30", "pair60"):
                    yield offset, snr, seed, False, mode
    # Continuous interfering note / targeted notch, with clean controls paired.
    for offset in (150, 200, 300):
        for seed in seeds:
            for mode in ("raw", "broad", "notch1030", "pair60",
                         "pair60+notch1030", "notch700"):
                yield offset, 0, seed, True, mode

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="experiments/cw/two_station_filter_results.jsonl")
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    if not available():
        raise RuntimeError("Built-in DeepCW decoder/models not available")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cases = list(plan(args.pilot))
    print("DeepCW min separation", PILEUP_FILTER_WIDTH_HZ, "Hz",
          "cases", len(cases), "truth", TRUTH, flush=True)
    start = time.perf_counter()
    with out.open("w") as f:
        for i, (offset, snr, seed, jammer, mode) in enumerate(cases, 1):
            x, _ = make_signal(offset, snr, seed, jammer)
            x = filter_audio(x, offset, mode)
            t = time.perf_counter()
            try:
                result = decode(x, offset)
            except Exception as e:
                result = {"error": repr(e), "cer": None}
            record = dict(offset_hz=offset, snr_db=snr, seed=seed,
                          jammer_1030=jammer, filter=mode,
                          duration_s=len(x) / SR,
                          elapsed_s=round(time.perf_counter()-t, 2), **result)
            f.write(json.dumps(record) + "\n")
            f.flush()
            print(f"{i:03d}/{len(cases)} Δ={offset:3} SNR={snr:3} "
                  f"jam={int(jammer)} {mode:17} CER={str(record['cer']):8} "
                  f"channels={record.get('opened_hz',[])} "
                  f"decoded={record.get('decoded',{})} "
                  f"({record['elapsed_s']:.1f}s)", flush=True)
    grouped = defaultdict(list)
    for line in out.read_text().splitlines():
        row = json.loads(line)
        if row.get("cer") is not None:
            grouped[(row["jammer_1030"],row["offset_hz"],row["snr_db"],row["filter"])].append(row["cer"])
    summary = [{"jammer": jam, "offset_hz": off, "snr_db": snr, "filter": mode,
                "n": len(scores), "mean_cer": round(float(np.mean(scores)), 4)}
               for (jam,off,snr,mode), scores in sorted(grouped.items())]
    sf = out.with_suffix(".summary.json")
    sf.write_text(json.dumps({"design": "alternating calls, no intentional overlap, 23 WPM",
                              "truth": TRUTH, "results": summary}, indent=2))
    print("SUMMARY", json.dumps(summary), flush=True)
    print("ELAPSED_SECONDS", round(time.perf_counter() - start, 1), flush=True)

if __name__ == "__main__":
    main()
