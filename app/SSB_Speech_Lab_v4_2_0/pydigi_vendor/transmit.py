# SPDX-License-Identifier: GPL-3.0-or-later
"""Audio-frequency transmit modulators for SSB Lab digital modes.

PSK: differential BPSK and convolutionally coded QPSK, 31.25/62.5 baud.
RTTY: 45.45 baud, 170 Hz FSK, 5-bit US-TTY, 1.5 stop bits.

The varicode and Baudot encoding tables are sourced from pydigi (GPLv3+).
QPSK's five-bit phase mapping comes from the ARRL PSK31 specification:
https://www.arrl.org/psk31-spec

These functions generate bounded-amplitude audio; they do not key a radio.
PTT, TX sound-device selection, abort and timing limits belong to digital.py.
"""
from __future__ import annotations

import numpy as np

from .varicode.psk_varicode import encode_text
from .varicode.baudot import BaudotEncoder


# ARRL: table indexed by five consecutive input bits, left bit first.
# 00000 -> 180 degrees, 00001 -> +90, 00010 -> -90, 00011 -> 0.
# Important: QPSK mode is NOT ordinary uncoded QPSK; each information bit
# contributes to five successive convolutionally coded phase increments.
QPSK_PHASE_DEGREES = (
    180, 90, -90, 0, -90, 0, 180, 90,
    0, -90, 90, 180, 90, 180, 0, -90,
    90, 180, 0, -90, 0, -90, 90, 180,
    -90, 0, 180, 90, 180, 90, -90, 0,
)


def _validate(tone_hz: float, sample_rate: int, max_seconds: float) -> None:
    if not (200.0 <= float(tone_hz) <= 3500.0):
        raise ValueError("TX tone must be between 200 and 3500 Hz")
    if int(sample_rate) != sample_rate or int(sample_rate) < 8000:
        raise ValueError("Invalid TX audio sample rate")
    if not (0.0 < float(max_seconds) <= 120.0):
        raise ValueError("Maximum transmission duration must be <= 120 seconds")


def _edges(audio: np.ndarray, sample_rate: int, ms: float = 8.0) -> np.ndarray:
    n = min(len(audio) // 2, max(1, round(sample_rate * ms / 1000)))
    if n:
        window = np.sin(np.linspace(0.0, np.pi/2, n)) ** 2
        audio[:n] *= window
        audio[-n:] *= window[::-1]
    return audio


def psk_encode(
    text: str, *, modulation: str = "bpsk", speed: int = 31,
    tone_hz: float = 1000.0, sample_rate: int = 48000,
    max_seconds: float = 119.0,
    qpsk_preamble_symbols: int = 64,
) -> np.ndarray:
    """Modulate Varicode text to continuous audio with raised-cosine shaping.

    The idle/preamble contains 64 repeated phase reversals; 40 zero bits
    flush the QPSK Viterbi traceback, followed by 24 unmodulated-carrier
    tail symbols. Neither mode applies additional frequency multiplication.
    BPSK uses phase increments 180 degrees for 0 and 0 for 1.
    QPSK uses the official rate-1/2 K=5 phase-table convolutional mapping.

    The output amplitude is <= 0.55 peak. The radio must use USB/USB-D for
    the standard QPSK sense of rotation; LSB reverses the constellation.
    """
    modulation = str(modulation).lower()
    if modulation not in ("bpsk", "qpsk"):
        raise ValueError("PSK modulation must be BPSK or QPSK")
    if int(speed) not in (31, 63) or speed != int(speed):
        raise ValueError("PSK speed must be 31 or 63")
    _validate(tone_hz, sample_rate, max_seconds)
    if (isinstance(qpsk_preamble_symbols, bool) or
        not isinstance(qpsk_preamble_symbols, int) or
        not 8 <= qpsk_preamble_symbols <= 128):
        raise ValueError("QPSK preamble symbols must be integer in 8..128")
    if modulation != "qpsk" and qpsk_preamble_symbols != 64:
        raise ValueError("Short preambles are experimental QPSK only")
    if not str(text):
        raise ValueError("Nothing to transmit")
    try:
        text.encode("latin-1")
    except UnicodeEncodeError as exc:
        raise ValueError("PSK Varicode supports Latin-1 text only") from exc

    baud = 31.25 if int(speed) == 31 else 62.5
    samples_per_symbol = sample_rate / baud
    if not float(samples_per_symbol).is_integer():
        raise ValueError("Sample rate is not an integral number of samples per PSK symbol")
    sps = int(samples_per_symbol)
    # Legacy default is 64 symbols; shorter QPSK preambles are opt-in
    # research-only. Never silently shorten interoperable transmissions.
    preamble = qpsk_preamble_symbols if modulation == "qpsk" else 64
    bits = "0" * preamble + encode_text(text) + "0" * 40 + "1" * 24
    if len(bits) * sps > sample_rate * float(max_seconds):
        raise ValueError("Message exceeds TX time limit; shorten the text")
    # A smooth I/Q interpolator avoids the spectral splatter of hard
    # 180- and 90-degree phase switching. The cosine transition occupies
    # one symbol; the complex baseband remains continuous between symbols.
    fraction = (1.0 - np.cos(np.pi * np.arange(sps) / sps)) * 0.5
    carrier = np.exp(2j*np.pi * float(tone_hz) * np.arange(sps) / sample_rate)
    audio = np.empty(len(bits) * sps, dtype=np.float32)
    previous = 1.0 + 0.0j
    phase_window = 0
    continuous_carrier_phase = 1.0 + 0.0j
    for i, bit in enumerate(bits):
        if modulation == "bpsk":
            shift = np.pi if bit == "0" else 0.0
        else:
            phase_window = ((phase_window << 1) | (bit == "1")) & 31
            shift = np.deg2rad(QPSK_PHASE_DEGREES[phase_window])
        updated = previous * np.exp(1j * shift)
        baseband = previous + (updated - previous) * fraction
        out = np.real(baseband * carrier * continuous_carrier_phase)
        audio[i*sps:(i+1)*sps] = (0.50*out).astype(np.float32)
        continuous_carrier_phase *= np.exp(2j * np.pi * float(tone_hz) * sps / sample_rate)
        previous = updated
    return _edges(audio, sample_rate)


def rtty_encode(
    text: str, *, tone_hz: float = 1000.0, shift_hz: float = 170.0,
    baud: float = 45.45, sample_rate: int = 48000,
    use_ita2: bool = False, max_seconds: float = 119.0,
) -> np.ndarray:
    """Continuous-phase RTTY AFSK with a 1-start / 5-data / 1.5-stop frame.

    USB audio: MARK=center-shift/2 (915 Hz at 1000-Hz centre), SPACE=
    center+shift/2 (1085 Hz). US-TTY figures are the default used by
    North American amateur radio; ITA-2 is an explicit option.
    """
    _validate(tone_hz, sample_rate, max_seconds)
    if abs(float(baud) - 45.45) > 0.01 or abs(float(shift_hz) - 170.0) > 0.01:
        raise ValueError("RTTY TX currently supports only 45.45 baud and 170 Hz shift")
    if not text:
        raise ValueError("Nothing to transmit")
    if not (150.0 < tone_hz - shift_hz / 2 and
            tone_hz + shift_hz / 2 < sample_rate / 2):
        raise ValueError("RTTY tones are outside the audio passband")
    encoder = BaudotEncoder(use_ita2=use_ita2)
    codes = []
    for char in str(text).upper():
        try:
            char.encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError(f"Unsupported RTTY character: {char!r}") from exc
        encoded = encoder.encode_char(char)
        if not encoded:
            raise ValueError(f"Unsupported RTTY character: {char!r}")
        codes.extend(code for _, code in encoded)
    if not codes:
        raise ValueError("Nothing encodable for RTTY TX")
    # 300-ms MARK lead-in gives the receiver its framing reference.
    # A 200-ms MARK tail returns the signal to the idle state.
    spans = [(1, 0.30 * baud)]
    for code in codes:
        spans.append((0, 1.0))
        spans.extend(((code >> i) & 1, 1.0) for i in range(5))
        spans.append((1, 1.5))
    spans.append((1, 0.20 * baud))
    samples_per_bit = sample_rate / baud
    total_samples = int(round(sum(bits for _, bits in spans) * samples_per_bit))
    if total_samples > sample_rate * max_seconds:
        raise ValueError("RTTY message exceeds TX time limit")
    audio = np.empty(total_samples, dtype=np.float32)
    mark, space = tone_hz - shift_hz/2, tone_hz + shift_hz/2
    phase = 0.0
    where = 0
    elapsed = 0.0
    for bit, length_bits in spans:
        elapsed += length_bits * samples_per_bit
        end = int(round(elapsed))
        n = end - where
        frequency = mark if bit else space
        pos = np.arange(n, dtype=np.float64)
        audio[where:end] = (0.50 * np.sin(phase + 2*np.pi*frequency*pos/sample_rate)).astype(np.float32)
        phase = (phase + 2*np.pi*frequency*n/sample_rate) % (2*np.pi)
        where = end
    return _edges(audio, sample_rate)
