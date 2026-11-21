# Bidirectional PSK and RTTY in SSB Lab — development branch

**Status:** Draft PR #7, not merged. Never assume computer audio tested on an
IC-7300 is equivalent to an on-air digital signal. The application does not
automatically switch the radio's operating mode or select transmit power.

## UI and operating modes

Choose **PSK** in Digital modes. Two buttons independently choose the
modulation **BPSK / QPSK** and rate **31 / 63**:

| PSK toggle | Internal RX/TX mode | Actual symbols per second |
| --- | --- | ---: |
| BPSK + 31 | psk31 | 31.25 |
| QPSK + 31 | qpsk31 | 31.25 |
| BPSK + 63 | psk63 | 62.5 |
| QPSK + 63 | qpsk63 | 62.5 |

The choice affects the existing live input/file/browser streaming receiver
and the text **Send** button. QPSK has four differential phase shifts and
rate-1/2, constraint-length-5 convolutional coding; RX uses continuous
16-state, soft-branch-metric Viterbi decoding with 32-symbol traceback.
No AFC is enabled. QPSK is **sideband sensitive**, unlike BPSK.
An optional, subordinate **Reverse QPSK receive polarity** checkbox
handles the opposite sideband. This leaves the two main PSK switches
unchanged and does **not** alter the outgoing QPSK waveform. The
independent public-domain 2006 gMFSK QPSK31 test at 1000 Hz required this
reverse setting and produced the complete specified 65-character text
without errors; the un-reversed receive polarity produced incorrect text.

RTTY also supports sending: 45.45 baud, 170 Hz shift, MARK 915 Hz and
SPACE 1085 Hz when TX audio centre is 1000 Hz; 5 data, one start,
1.5 stop bits, US-TTY Baudot figures by default. The 8-kHz corrected
RTTY receiver and its 48-kHz streaming adaptor are retained.

The PSK TX modulator uses official ARRL five-bit QPSK phase mapping,
pydigi's Varicode table, 64 zero-bit preamble, 40 zero-bit traceback
flushing, 24 one-bit postamble and full-symbol raised-cosine I/Q phase
transitions. Both PSK and RTTY outputs are <= 0.55 peak float32.

## Transmit audio and keying

This feature **generates mono 48-kHz analog-frequency audio** through
the same SoundDevice OutputStream mechanism formerly restricted to CW.

1. Configure flrig and the IC-7300 correctly for digital audio.
2. Select the radio's **USB audio OUTPUT** in the new
   **Transmit audio output** dropdown (not the USB audio input, BlackHole
   monitor, or MacBook internal speakers).
3. Tune/select the desired **audio centre frequency** and modulation/rate.
   For QPSK use the correct radio sideband/USB-D convention; LSB reverses
   the modulation's quadrature sense.
4. Test with **Key PTT** unchecked to validate output without keying RF;
   test with the radio connected to a dummy load or at low power first.
5. Key PTT only after the correct output interface is selected; the
   backend also rejects a PTT-enabled send with no explicit output.
6. Use Stop/Esc to abort. flrig PTT is keyed approximately 200 ms before
   output begins and is released on normal completion or exception.
   The existing 120-second hard limit and 5-second idle watchdog remain.
   A TX message that would exceed 119 seconds is rejected before keying.
   Use modest radio audio drive and watch for *no ALC action*.

Output-device enumeration is GET /api/digital/tx/devices; message
transmission is POST /api/digital/tx with the same fields as CW,
including selected output-device ID and internal mode. No transmission
occurs during test audio synthesis or file decoding. PTT can only be
keyed by an explicit user Send action with the checkbox on.

## Test and release gates

CI workflow: .github/workflows/digital-bidirectional.yml

- BPSK31/BPSK63/QPSK31/QPSK63 generated audio decoded back to exact
  text through the 48-kHz streaming adapter, including arbitrary chunks.
- US-TTY RTTY generated audio decoded by the fixed RTTY streaming class
  with zero framing errors.
- Invalid/unencodable inputs and transmissions longer than limit rejected.
- Previous PSK31 and RTTY decoder tests pass.
- Independent gMFSK QPSK31 known-text
  https://commons.wikimedia.org/wiki/File:PSK31_sample.ogg
  is an **advisory independent interoperability test**, not a pass
  inferred from shared-source round-trip.
- Actual radio output, sound-card routing, splatter, PTT timing, audio
  calibration, QPSK63 external compatibility and adjacent-station
  interference require controlled hardware/fldigi verification.

The vendor code retains GPL-3.0-or-later obligations inherited from
pydigi. Convolutional QPSK follows:
https://www.arrl.org/psk31-spec .
