#!/usr/bin/env python3
"""Reproduce W6IWI off-air RTTY benchmarks with the actual SSB Lab decoder.

Input WAVs are NOT included (they can be downloaded from the source).
These are estimated *full-stream* CER values against a reconstructed,
not independently transcribed, 100-line reference. Extras/omissions and
framing/control characters contribute to Levenshtein distance.

Install: pip install numpy scipy soundfile rapidfuzz
Run:
  python tests/benchmark_rtty_w6iwi.py \
      --march '/path/to/websdr_recording_2022-03-15T05_45_16Z_7086.0kHz.wav' \
      --june '/path/to/websdr_recording_2022-06-14T23_08_37Z_14086.0kHz.wav' \
      --april '/path/to/websdr_recording_2024-04-15T23_12_30Z_14089.1kHz.wav'

The test signals and 30x70 RY sequence are documented at
https://w6iwi.org/rtty/audio/ and https://w6iwi.org/rtty/DspTU2/ .
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pydigi_vendor.modems.rtty_decoder_fixed import RTTYDecoder

PHRASE = "THE QUICK BROWN FOX JUMPED OVER THE LAZY DOG'S BACK. TEST DE W6IWI"
FOX_REFERENCE = "".join(f"\r\n\r\n{i:02} {PHRASE}" for i in range(100))
PRESETS = {
    "march": (2047.0, 2215.0, "fox"),
    "june": (2122.0, 2292.0, "fox"),
    "april": (2118.0, 2288.0, "ry"),
}


def benchmark(label: str, path: str) -> dict:
    mark, space, test = PRESETS[label]
    chars = []
    with sf.SoundFile(path) as f:
        if f.samplerate != 8000 or f.channels != 1:
            raise ValueError(f"{path}: expected mono PCM at 8,000 samples/s")
        receiver = RTTYDecoder(
            baud=45.45, shift=mark-space,
            stop_bits=1.5, sample_rate=8000, frequency=(mark+space)/2,
            use_ita2=False, use_afc=False, use_dcd=False,
            text_callback=chars.append,
        )
        while True:
            block = f.read(65536, dtype="float32")
            if len(block) == 0:
                break
            receiver.process(block)
        duration = len(f)/f.samplerate
    text = "".join(chars)
    result = {
        "recording": label,
        "seconds": round(duration, 3),
        "mark_hz": mark,
        "space_hz": space,
        "characters_emitted": len(text),
        "framing_errors": receiver.errors,
        "verified_against_independent_ground_truth": False,
    }
    if test == "fox":
        try:
            from rapidfuzz.distance import Levenshtein
        except ImportError as err:
            raise SystemExit("Please install rapidfuzz to compute Levenshtein CER") from err
        distance = Levenshtein.distance(FOX_REFERENCE, text)
        result.update({
            "reference_chars": len(FOX_REFERENCE),
            "edit_distance": distance,
            "estimated_cer": round(distance/len(FOX_REFERENCE), 6),
            "fully_correct_repeated_phrases": text.count(PHRASE),
        })
    else:
        # Each documented April transmission has 30 lines with 35 RY pairs:
        # 1050 R + 1050 Y. Counts alone are NOT character accuracy.
        result.update({
            "R_characters": text.count("R"),
            "Y_characters": text.count("Y"),
            "expected_R": 1050,
            "expected_Y": 1050,
            "test_de_w6iwi_headers": text.count("TEST DE W6IWI"),
        })
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in PRESETS:
        parser.add_argument("--"+key, type=str, help=key+" recording path")
    opts = parser.parse_args()
    results = [benchmark(name, getattr(opts, name))
               for name in PRESETS if getattr(opts, name)]
    if not results:
        parser.error("At least one of --march, --june or --april is needed")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
