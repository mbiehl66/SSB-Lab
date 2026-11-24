# Standalone radio server — experimental phase 1

Requirements (user): contest RX end-to-end <= 50 ms, normal RX <= 150 ms,
including all noise suppression. These apply to local and LAN listening.
Do not trade intelligibility for latency without measuring both. Neither
limit is validated by this prototype. The existing application is unchanged.

## Architecture
Hardware ownership (USB audio and CI-V) is separate from DSP, network
transport, and clients. One hardware capture, multiple bounded subscribers.
CI-V and audio use independent execution paths. Next: single-reader CI-V
dispatcher, DSP runtime independent of the browser, low-latency client
playback with adaptive clock-drift correction, server-side decoding,
authenticated TX/PTT lease and watchdog. Existing worklets should be
regression-tested before and after migration. Waterfall frames remain
native IC-7300 scope data, not reconstructed from the narrow IF.

## Phase 1: native RX probe (not a replacement UI)
Stop SSB Lab and wfview/flrig first; do not run two hardware owners. Select
the IC-7300 USB codec explicitly. Set the radio's USB output to AF or IF as
needed; the server does not modify this setting. IF is preserved as raw
48 kHz mono float32, not suitable for direct listening without demodulation.
The server has no TX/PTT implementation. Frequency writes are opt-in.
The existing CI-V driver (including its serial lock and timeouts) is reused
as a baseline, not optimized yet. It enables the radio's scope output.

From the app directory on the host, using its existing Python environment:

    python -m pip install -r requirements-radio-server.txt
    python -m ssb.radio_server.server --list-devices
    python -m ssb.radio_server.server --device N --mode contest

In another terminal:

    python -m ssb.radio_server.probe http://127.0.0.1:8765 --seconds 60

For CAT and scope add --serial /dev/cu.usbserial-... (actual path).
Add --allow-tune only when you want to test frequency changes.
GET /v1/state reports capture and cached radio state.
POST /v1/tune accepts {"hz": 14074000}; returns CAT timing and success.
GET /v1/scope is a WebSocket with latest scope JSON (not browser-rendered).
GET /v1/audio is a binary WebSocket, one packet per capture callback:
little-endian header <QQQI (sequence, estimated ADC monotonic ns or zero,
callback monotonic ns, flags; bit 0 = input overflow) plus float32 PCM.
No encoding, no neural DSP, no audio playback yet.

For LAN tests only on a trusted network, set the same long random token on
both machines, using the shell's SSB_RADIO_TOKEN environment variable,
then launch with --bind 0.0.0.0. Point the probe at the host's LAN address.
The prototype uses plaintext HTTP/WS: do not expose it to the Internet;
use localhost or a private encrypted tunnel if the network is untrusted.
No browser interface or remote TX is enabled.

Repeat local and LAN in both profiles. Save the JSON from each probe.
Compare missing packets, ADC-to-callback estimate, input latency reported by
PortAudio, server evictions, interarrival percentiles and sender intervals.
No cross-host monotonic clock subtraction: one-way delay and full acoustic
latency require synchronized measurement or a physical reference/loopback.
A slow TCP receiver can buffer data beyond application queues; this remains
to be addressed in the playback client. Test actual RX with DSP and audio
output using an injected identifiable waveform and simultaneous reference
recording; report p50/p95/p99/max and dropouts, including waterfall and
CAT load. Do not declare success from average packet timing alone.

## Tests
    python -m unittest discover -s tests -p 'test_radio_server*.py'

Hardware-independent unit tests cover queue eviction, age rejection, header,
and profile requirements. Hardware tests and full end-to-end validation
remain outstanding.

## Hardware baseline protocol (2026-11-24)

Use the same radio, USB output mode, USB cable and computer throughout. Quit
legacy SSB Lab and other radio owners. Set --device to the USB Audio CODEC.
Run the server separately in each mode; use the probe for at least 60 s,
preferably 600 s. On the host:

    python -m ssb.radio_server.probe http://127.0.0.1:8765 --same-host --seconds 60 > contest-local.json

Restart server with --mode normal and repeat into normal-local.json. Repeat
both modes from a second computer on the LAN (omit --same-host and use the
host IP and same token). The probe reports warmed state-HTTP RTT before the
stream; it does not measure one-way LAN delay. Repeat with --serial and scope
subscribed when testing radio load. No TX required. Preserve all JSON files.
The PortAudio ADC estimate excludes any earlier delay within the radio; a
physical RF/reference or audio loopback measurement and playback client are
still necessary for full latency verification. Do not claim a 50/150 ms pass
from these diagnostic measurements alone.
