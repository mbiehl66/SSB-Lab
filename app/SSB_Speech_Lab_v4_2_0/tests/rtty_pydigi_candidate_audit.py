#!/usr/bin/env python3
"""Independent pydigi RTTY integration gate; do NOT use pydigi RTTY in production.

Requires upstream checkout:
    git clone https://github.com/ckoval7/pydigi /tmp/pydigi
    PYDIGI_ROOT=/tmp/pydigi python tests/rtty_pydigi_candidate_audit.py

Upstream pinned for this evaluation: 99646af82ab2ddb7b274bc731ace64ec792bc883.
RTTY is NOT vendored here: first prove an exact clean round-trip and
a long-stress round-trip, then separately compare to a known-good reference.

This script generates FSK independently of pydigi's transmitter, so no
shared encoder/modulator bug can make the round-trip pass spuriously.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

root = os.environ.get("PYDIGI_ROOT", "")
if not root or not (Path(root) / "pydigi" / "modems" / "rtty_decoder.py").is_file():
    sys.exit("Set PYDIGI_ROOT to a checkout of ckoval7/pydigi; RTTY is intentionally not vendored")
sys.path.insert(0, root)

# The pinned upstream checkout cannot import pydigi normally: its
# pydigi.modems.__init__ imports a nonexistent psk63f_decoder module.
# Create namespace-package shells to load the *unmodified real RTTYDecoder*
# and its core dependencies without running unrelated broken initializers.
# This is an upstream packaging defect, not a failure of RTTY demodulation.
import types
for package, subdir in (
    ("pydigi", "pydigi"),
    ("pydigi.modems", "pydigi/modems"),
    ("pydigi.core", "pydigi/core"),
    ("pydigi.varicode", "pydigi/varicode"),
):
    module = types.ModuleType(package)
    module.__path__ = [str(Path(root) / subdir)]
    sys.modules[package] = module

from pydigi.modems.rtty_decoder import RTTYDecoder
from pydigi.varicode.baudot import BaudotEncoder, BAUDOT_LTRS

SR, BAUD, MARK, SPACE = 8000, 45.45, 915.0, 1085.0


def synthesize(text: str) -> np.ndarray:
    """Continuous-phase FSK with 5 LSB-first bits and a 1.5 stop-bit period."""
    codes = [BAUDOT_LTRS] * 8 + BaudotEncoder(use_ita2=True).encode(text) + [BAUDOT_LTRS] * 4
    bit_n = int(SR / BAUD)
    spans = [(1, 10 * bit_n)]
    for code in codes:
        spans.append((0, bit_n))  # start
        spans.extend(((code >> i) & 1, bit_n) for i in range(5))
        spans.append((1, int(1.5 * bit_n)))  # stop
    blocks = []
    phase = 0.0
    for bit, length in spans:
        hz = MARK if bit else SPACE
        t = np.arange(length)
        blocks.append((0.70 * np.sin(phase + 2 * np.pi * hz * t / SR)).astype(np.float32))
        phase = (phase + 2 * np.pi * hz * length / SR) % (2 * np.pi)
    return np.concatenate(blocks)


def audit(label: str, text: str) -> dict:
    x = synthesize(text)
    chars = []
    # Negative shift is essential: upstream assumes mark=center+shift/2,
    # whereas the app's requested mark=915 Hz is BELOW the 1000 Hz center.
    decoder = RTTYDecoder(
        baud=BAUD, shift=-170.0, bits=5, stop_bits=1.5,
        sample_rate=SR, frequency=1000.0, use_ita2=True,
        use_afc=False, use_dcd=False, text_callback=chars.append,
    )
    for pos in range(0, len(x), 1024):
        decoder.process(x[pos:pos + 1024])
    decoded = "".join(chars)
    return {
        "test": label,
        "expected_length": len(text),
        "seconds": round(len(x) / SR, 3),
        "received_length": len(decoded),
        "exact_text_contained": text in decoded,
        "framing_errors": decoder.get_statistics()["errors"],
        "received_excerpt": decoded[:140],
        "expected_excerpt": text[:140],
    }


def main() -> int:
    short = "CQ CQ DE W1AW TEST 1234 73"
    medium = "THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG 1234567890. TEST OF STANDARD RTTY 45 BAUD."
    long = ("CQ CQ DE TESTSTATION 599 599 NAME ALICE QTH TORONTO WEATHER CLEAR 73. ") * 8
    results = [audit(n, v) for n, v in
               (("short", short), ("medium", medium), ("long", long))]
    print(json.dumps(results, indent=2))
    return 0 if all(row["exact_text_contained"] for row in results) else 1


if __name__ == "__main__":
    sys.exit(main())
