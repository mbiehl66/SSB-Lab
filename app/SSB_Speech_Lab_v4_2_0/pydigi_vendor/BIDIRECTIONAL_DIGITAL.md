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
and the text **Send** button.

### Audio-frequency placement (receive and transmit)

While digital mode is selected, **click or drag within the existing
Band Scope audio spectrum** to set the centre frequency. A yellow
marker indicates the PSK tone. For RTTY, two colour-distinguished markers
show the MARK and SPACE tones, 85 Hz to either side of the selected
centre. The same frequency is passed to both the receiver and TX
waveform generator. The existing **RX/TX audio centre (Hz)** numeric
field permits **1 Hz fine adjustments** without changing the radio
dial-frequency field in MHz.

During mouse movement or field entry, only the marker moves. The decoder
restarts once after mouse release or numeric-field commit, preserving
already received text. TX is not triggered by tuning; Send remains
the only transmission action.

Do **not** add a second digital waterfall. The checked-in development
frontend exposes a spectrum canvas (`#spectrum`) but **does not contain
the selectable Band Scope waterfall UI described by the operator**.
The click handler is currently connected to that existing spectrum.
When the branch containing the selectable waterfall is available, attach
the same centre-frequency setter to its existing canvas with that
canvas's verified frequency-axis mapping; do not assume a 0–4000 Hz
mapping for a possibly RF-scaled display.

QPSK has four differential phase shifts and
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
2. Type a message in the existing **Transmit text** field, select the
   digital mode and audio tone, and click the existing **Send (Enter)** button.
   No transmit audio-output selector is displayed.
3. With **Key PTT** checked, the backend automatically chooses the
   recognized IC-7300 / USB Audio CODEC audio **output** (never Mac speakers
   or BlackHole). If there are multiple possible radio USB outputs, it
   uses an unambiguous shared input/output device or the radio output
   configured as the macOS default; otherwise it refuses to key PTT
   and reports a diagnostic. A missing radio output also fails before PTT.
4. With **Key PTT** unchecked, the app plays test audio through the macOS
   default output without transmitting RF.
5. For QPSK use the correct radio sideband/USB-D convention; LSB reverses
   the modulation's quadrature sense. Use a dummy load or low power for
   initial hardware tests and modest audio drive (no ALC action).
6. Stop/Esc aborts transmission. flrig PTT is keyed approximately 200 ms
   before audio and released upon normal completion or exception.
   The existing 120-second hard limit and 5-second idle watchdog remain.
   Messages exceeding 119 seconds are rejected before keying.

Transmissions use `POST /api/digital/tx` with message text, internal
mode and tone. There is no transmit-device enumeration endpoint. A
legacy `device` API field is ignored when PTT is enabled so callers
cannot accidentally route keyed radio audio to speakers.
The TX device is resolved anew on each Send, allowing reconnection
between contacts. PTT can only be keyed by an explicit Send action
with its checkbox enabled.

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
