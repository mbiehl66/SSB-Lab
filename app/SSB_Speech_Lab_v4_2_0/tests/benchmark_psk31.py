#!/usr/bin/env python3
"""Measured PSK31 decoding audit: known text, 194-char regression and WAVs.

Audits the *existing* pydigi-derived BPSK31 receiver without replacing it.
Test audio synthesis is independent of the pydigi PSK transmitter: pure
differential 180-degree transitions for logic zero and the externally
specified varicode bitstream; phases are pulse-smoothed at symbol edges.
The text-to-bits table is sourced from the app's public varicode table,
which is separately verified by literal examples. WAV tests use externally
generated and actual on-air files (if present).

Runs in GitHub Actions; intentionally informational, not pass/fail, because
the long-message receive failure is being characterized.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from scipy.signal import resample_poly
import soundfile as sf

from pydigi_vendor.modems.psk_decoder import PSKDecoder
from pydigi_vendor.streaming import StreamingPSK31
from pydigi_vendor.varicode.psk_varicode import encode_text

FS = 8000
BAUD = 31.25
SPB = 256
KNOWN_TEXT = "The Quick Brown Fox Jumped Over The Lazy Dog 1234567890 Times!"
MSG77 = ("CQ CQ DE W1AW TEST PSK31 READABILITY 1234567890 " * 3)[:77]
MSG194 = ("CQ CQ DE W1AW REPORT 599 NAME ALICE QTH TORONTO " * 5)[:194]
MSG560 = ("CQ CQ DE TESTSTATION 599 NAME ALICE QTH TORONTO WEATHER CLEAR 73 " * 10)[:560]
WARNING = re.compile(r"\n\[PSK31 caution:[^]]+\]\n")


def synth_bpsk(text: str, hz: float = 1000.0, snr_db=None, seed=20261120):
    """Independent continuous-carrier DBPSK31 test transmitter at 8 kHz."""
    assert encode_text("e") == "1100"
    assert encode_text(" ") == "100"
    bits = "0" * 80 + encode_text(text) + "0" * 40
    reversals = np.fromiter((-1 if b == "0" else 1 for b in bits), dtype=np.int8)
    signs = np.cumprod(reversals).astype(np.float32)
    baseband = np.repeat(signs, SPB)
    # Symmetric, finite-duration transition across symbol boundaries,
    # retaining the BPSK phase inversion and avoiding abrupt spectral splatter.
    # This is a transmission waveform, not the decoder's matched filter.
    kernel = np.hanning(129).astype(np.float32)
    kernel /= kernel.sum()
    baseband = np.convolve(baseband, kernel, mode="same").astype(np.float32)
    t = np.arange(len(baseband)) / FS
    x = (0.65 * baseband * np.cos(2*np.pi*hz*t)).astype(np.float32)
    if snr_db is not None:
        rng = np.random.default_rng(seed)
        noise = rng.standard_normal(len(x)).astype(np.float32)
        power = float(np.mean(x.astype(np.float64)**2))
        x += noise*np.sqrt(power*10**(-snr_db/10))
    return x


def clean_warning(text: str) -> str:
    return WARNING.sub("", text)


def distance(a: str, b: str) -> int:
    # Explicit edit distance, no approximate SequenceMatcher.
    previous = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(current[-1]+1, previous[j]+1,
                               previous[j-1]+int(x != y)))
        previous = current
    return previous[-1]


def compare(name, expected, got, decoder):
    got = clean_warning(got)
    return {
        "test": name,
        "reference_chars": len(expected) if expected is not None else None,
        "decoded_chars": len(got),
        "exact_reference_contained": (expected in got) if expected else None,
        "edit_distance_full_output": distance(expected, got) if expected else None,
        "cer_full_output": round(distance(expected, got)/max(1,len(expected)), 4) if expected else None,
        "first_160_decoded": repr(got[:160]),
        "last_100_decoded": repr(got[-100:]),
        "stats": decoder.get_stats(),
    }


def direct_decode(x, hz=1000.0, *, chunk=8192, squelch=False):
    chars = []
    dec = PSKDecoder(baud=BAUD, sample_rate=FS, frequency=hz,
                     afc_enabled=False, squelch_enabled=squelch)
    dec.set_text_callback(chars.append)
    for pos in range(0,len(x),chunk):
        dec.process(x[pos:pos+chunk])
    return "".join(chars), dec


def streaming_decode(x, hz=1000.0, *, chunk=48000, squelch_override=None):
    # Uses EXACTLY the existing 48kHz HTTP/file adapter, including its
    # real 48k-to-8k FIR and its default squelch setting.
    x48 = resample_poly(x, 6, 1)
    dec = StreamingPSK31(tone_hz=hz)
    if squelch_override is not None:
        dec.decoder.squelch_enabled = bool(squelch_override)
    chunks = []
    for pos in range(0,len(x48),chunk):
        chunks.append(dec.process(x48[pos:pos+chunk]))
    return "".join(chunks), dec.decoder


def decode_wav(path, hz, max_seconds=None):
    with sf.SoundFile(path) as f:
        rate = f.samplerate
        frames = len(f) if max_seconds is None else min(len(f),int(max_seconds*rate))
        audio = f.read(frames, dtype="float32", always_2d=True)[:, 0]
    if rate != FS:
        audio = resample_poly(audio, FS, rate)
    return streaming_decode(audio, hz=hz)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dog", type=str, help="Scott Harden dog31.wav, 1kHz known text")
    parser.add_argument("--psat", type=str, help="K4KDR/NO-84 on-air two-stream PSK31 WAV")
    parser.add_argument("--synthetic-only", action="store_true")
    args = parser.parse_args()

    rows = []
    cases = [
        ("clean_77_direct", MSG77, 1000.0, None),
        ("clean_194_direct", MSG194, 1000.0, None),
        ("clean_560_direct", MSG560, 1000.0, None),
        ("awgn_5db_77_direct", MSG77, 1000.0, 5),
        ("offset_plus_2hz_77_direct", MSG77, 1002.0, None),
    ]
    for label, text, freq, snr in cases:
        x = synth_bpsk(text, hz=freq, snr_db=snr)
        got, dec = direct_decode(x, hz=1000.0)
        rows.append(compare(label, text, got, dec))
        print("RESULT "+json.dumps(rows[-1], default=float), flush=True)

    x194 = synth_bpsk(MSG194)
    got, dec = direct_decode(x194, hz=1000.0, squelch=True)
    rows.append(compare("clean_194_direct_squelch_on", MSG194, got, dec))
    print("RESULT "+json.dumps(rows[-1], default=float), flush=True)
    got, dec = streaming_decode(x194, hz=1000.0, chunk=17033,
                                squelch_override=False)
    rows.append(compare("clean_194_stream_squelch_off", MSG194, got, dec))
    print("RESULT "+json.dumps(rows[-1], default=float), flush=True)

    for name,text in (("clean_77_stream",MSG77),("clean_194_stream",MSG194)):
        x = synth_bpsk(text)
        got, dec = streaming_decode(x, hz=1000.0, chunk=17033)
        rows.append(compare(name, text, got, dec))
        print("RESULT "+json.dumps(rows[-1], default=float), flush=True)

    if args.dog:
        got, dec = decode_wav(args.dog, hz=1000.0)
        rows.append(compare("independent_scott_harden_dog31", KNOWN_TEXT, got, dec))
        print("RESULT "+json.dumps(rows[-1], default=float), flush=True)
    if args.psat:
        for hz in (310.0,2369.0):
            got, dec = decode_wav(args.psat, hz=hz, max_seconds=40)
            rows.append(compare("onair_PSAT_NO84_"+str(hz)+"Hz", None, got, dec))
            print("RESULT "+json.dumps(rows[-1], default=float), flush=True)

    # This is intentionally not a release gate: record actual errors.
    print("PSK31_TEST_AUDIT_COMPLETE "+json.dumps(
        [{"case":r["test"],"cer":r["cer_full_output"],"chars":r["decoded_chars"]}
         for r in rows]), flush=True)


if __name__ == "__main__":
    main()
