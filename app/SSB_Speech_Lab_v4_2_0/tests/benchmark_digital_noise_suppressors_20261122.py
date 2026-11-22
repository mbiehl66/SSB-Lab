#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated known-text experimental PSK/RTTY receivers from staged pydigi.

These are not the current main branch's external-fldigi decoder integration.
pydigi PhaseAFC feedback is disabled in StreamingPSK (staged wrapper).
"""
from __future__ import annotations
import re,time,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from pydigi_vendor.transmit import psk_encode,rtty_encode
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker
from pydigi_vendor.rtty_streaming import StreamingRTTY
SR=48000
SHA_REAL="2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6"
TX_TEXTS=(
 "CQ CQ DE VE3MQS RST 579 QSL 73 TEST 12345 K",
 "QRZ QRZ DE W2ABC PSK RADIO TEST 599 RYRY 73 K",
)
RTTY_TEXTS=(
 "CQ CQ DE VE3MQS 599 73 RYRY TEST",
 "QRZ DE W2ABC RST 579 TEST RYRY K",
)
QRM="CQ DX DE W6HFR TEST RST 599 QRZ 73"
WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
def synth(text,mode,hz=1000):
    if mode=="RTTY":return rtty_encode(text,tone_hz=hz)
    return psk_encode(text,modulation="qpsk" if mode.startswith("Q") else "bpsk",
        speed=63 if mode.endswith("63") else 31,tone_hz=hz)
def receiver(mode,tone_hz=1000):
    if mode=="RTTY":return StreamingRTTY(tone_hz=tone_hz,use_ita2=False)
    speed=63 if mode.endswith("63") else 31
    if mode.startswith("Q"):
        return StreamingQPSKTracker(tone_hz=tone_hz,speed=speed,
            acquire_symbols=24,traceback_symbols=32,
            early_survivor_release=True,early_min_symbols=16)
    return StreamingPSK(tone_hz=tone_hz,modulation="bpsk",speed=speed,
                        filter_profile="kaiser055")
def decode(audio,mode,tone_hz=1000):
    rx=receiver(mode,tone_hz=tone_hz)
    start=time.perf_counter()
    output=[rx.process(audio[k:k+4096]) for k in range(0,len(audio),4096)]
    text=WARN.sub("","".join(output))
    return text,rx.diagnostics(),time.perf_counter()-start
