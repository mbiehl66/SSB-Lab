"""Morse alphabet and keyed CW waveform generation."""
from __future__ import annotations
import numpy as np

MORSE = {
    'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.',
    'G': '--.', 'H': '....', 'I': '..', 'J': '.---', 'K': '-.-', 'L': '.-..',
    'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.',
    'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-',
    'Y': '-.--', 'Z': '--..', '0': '-----', '1': '.----', '2': '..---',
    '3': '...--', '4': '....-', '5': '.....', '6': '-....', '7': '--...',
    '8': '---..', '9': '----.', '/': '-..-.', '?': '..--..', '.': '.-.-.-',
    ',': '--..--', '=': '-...-', '+': '.-.-.', '-': '-....-', ':': '---...',
    "'": '.----.', '!': '-.-.--', '@': '.--.-.', '(': '-.--.', ')': '-.--.-',
    '&': '.-...', ';': '-.-.-.', '_': '..--.-', '"': '.-..-.', '$': '...-..-',
}
REVERSE = {v: k for k, v in MORSE.items()}

def _ramp(n, sr, ms=5):
    k = max(1, int(sr * ms / 1000))
    r = np.linspace(0.0, 1.0, k, dtype=np.float32)
    w = np.ones(n, dtype=np.float32)
    if n > 2 * k:
        w[:k] = r
        w[-k:] = r[::-1]
    return w


def cw_encode(text, wpm=20, tone_hz=700, sample_rate=16000):
    """Text -> keyed sine. Timing is 1.2 s / wpm per dot."""
    unit = 1.2 / max(5.0, float(wpm))
    sr = int(sample_rate)
    parts = []
    gap = lambda sec: np.zeros(max(1, int(round(sec * sr))), dtype=np.float32)
    t = np.arange(int(round(unit * sr)), dtype=np.float32) / sr
    dot = (np.sin(2 * np.pi * tone_hz * t) * 0.6).astype(np.float32) * _ramp(len(t), sr)
    dash_t = np.arange(int(round(3 * unit * sr)), dtype=np.float32) / sr
    dash = (np.sin(2 * np.pi * tone_hz * dash_t) * 0.6).astype(np.float32) * _ramp(len(dash_t), sr)
    for i, word in enumerate(str(text).upper().split(' ')):
        if i:
            parts.append(gap(7 * unit))
        for j, ch in enumerate(word):
            code = MORSE.get(ch)
            if not code:
                continue
            if j:
                parts.append(gap(3 * unit))
            for k, sym in enumerate(code):
                if k:
                    parts.append(gap(unit))
                parts.append(dash if sym == '-' else dot)
    if not parts:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate([gap(0.10)] + parts + [gap(7 * unit)])
