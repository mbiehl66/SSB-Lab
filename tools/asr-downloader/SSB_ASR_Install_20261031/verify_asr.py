#!/usr/bin/env python3
"""Fail fast unless dependencies and weights match the earlier ASR run."""
import importlib.metadata
import json
from pathlib import Path
from fetch_model import verify_model

ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "faster-whisper": "1.2.1", "ctranslate2": "4.8.4", "jiwer": "4.0.0",
    "soundfile": "0.14.0", "scipy": "1.17.0", "numpy": "2.3.5"
}

def main():
    bad=[]
    for name, expected in EXPECTED.items():
        try: value=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: value="NOT INSTALLED"
        print(f"{name}: {value} (expected {expected})")
        if value!=expected: bad.append(name)
    bad+=verify_model(ROOT/"asr_model")
    if bad: raise SystemExit("Verification failed: " + ", ".join(bad))
    from faster_whisper import WhisperModel
    model = WhisperModel(str(ROOT/"asr_model"),device="cpu",compute_type="int8",cpu_threads=4)
    print("ASR model loaded successfully on CPU with INT8 / 4 threads.")
    del model

if __name__ == "__main__": main()
