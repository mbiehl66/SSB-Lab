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

## Phase 2 — headless IF/AF and native playback (supersedes phase 1 limitations)

The original app is untouched. The native RX path now supports explicit
AF pass-through or real 12 kHz IF demodulation and a separate unchanged
raw stream. It is not automatic IF detection/carrier tracking, and it
does not include noise suppression, digital decoding or TX. The legacy
worklet's fixed side-filter coefficients and baseband orders are reproduced
in SciPy; full reference-worklet equivalence is not yet established.

    python -m pip install -r requirements-radio-server.txt
    python -m ssb.radio_server.server --list-devices
    python -m ssb.radio_server.server --device N --input if --sideband usb --mode contest

In another terminal (same machine or trusted LAN, with token as documented):

    python -m ssb.radio_server.listen --list-devices
    python -m ssb.radio_server.listen http://127.0.0.1:8765 --device M --seconds 60

Choose actual speakers/headphones for M, not radio USB output. Change
--input to af if radio USB output is AF. Use --carrier and --sideband to
match the actual IF. The radio is not automatically reconfigured. CAT
frequency updates do not yet retune the DSP oscillator. For a capture block
sweep use --block 64, 128, 256, 512 or 1024 (one value per run).
/v1/listen uses the same packet header as /v1/audio, but mono AF payload.
The client reports buffer occupancy, gaps, software overruns/underruns and
PortAudio output underflows/latency. Occupancy feedback is experimental;
actual clock drift, audio quality and hardware playback remain untested.
No PTT or TX support. Do not run concurrently with legacy hardware owners.

Eight unit tests passed locally in Linux (0.344 s). In an additional
in-process localhost WebSocket integration test, 400 packets per stream
per mode were delivered without queue evictions or expiry; raw packet bytes
matched exactly and processed peak was within 0.16 Hz of 700 Hz.
This was a send-and-receive loop, not real-time LAN/hardware testing.

5000 IF DSP calls per mode, measured on Linux:
| Mode | Median compute ms | p99 ms | Max ms |
| --- | ---: | ---: | ---: |
| Contest | 0.067 | 0.323 | 2.350 |
| Normal | 0.082 | 0.308 | 3.290 |

The IF FIR itself has 127 samples (2.646 ms) group delay; the IIR delay
varies with frequency. Compute time is not total DSP signal delay.
Both-client delivery (including demodulation) median/p99/max:
contest 0.243/0.527/0.669 ms; normal 0.237/0.533/0.820 ms.
No hardware, playback device or true LAN testing was possible.
A WebSocket close-handshake bug found in integration was corrected.

## Phase 3 — thin browser client and server-side AF filters

The production design is a thin client: no RF/IF demodulation, radio
filtering, neural inference or digital decoding in the browser. Only audio
buffering/resampling, playback, visualization and controls live there.
The original UI remains unchanged. All clients share one server filter
configuration for now. Radio tuning remains opt-in and RX only.

On host localhost, run the server with --input if or af, then visit
http://127.0.0.1:8765 in a browser and tap Connect / listen.
For iPad/other LAN browsers, launch with --bind 0.0.0.0 and a trusted
certificate and matching key (--cert /path/cert.pem --key /path/key.pem).
Set SSB_RADIO_TOKEN to a long random secret as in phase 1. Open
https://HOSTNAME:8765 on the iPad, with HOSTNAME matching the certificate;
the iPad must trust its issuing CA. Enter the token and tap Connect.
Never expose this prototype to the public Internet. No TX.
Native probe clients can still use bearer authentication. Browser login
uses a same-origin HttpOnly cookie and rejects cross-origin requests.
A trusted HTTPS setup is required for browser AudioWorklet on the LAN.

The thin UI is deliberately minimal, with live waterfall (requires
--serial), opt-in frequency tuning, and shared bandpass/manual notch
configuration. AF filtering is stateful on the server and default-off.
The four-pole HP/LP and manual notch coefficient formulas follow existing
filter designs; adaptive tracking, fades/order switching, blankers,
solar/furnace suppression and neural filters are not yet migrated.
Server DSP still executes on the event loop; isolate heavier stages in a
bounded worker before enabling them. No automatic IF tracking, production
GUI, or remote TX. Browser buffering targets 12 ms contest / 30 ms normal,
with 25/70 ms maximum ring occupancy, not overall latency limits.
Browser/OS queues and hardware latency remain to be measured.

Local Linux validation: all 11 unit tests passed (0.388 s); browser JS
syntax checks passed. Tests cover static filter rejection, block continuity,
invalid settings, authorization, cross-origin rejection, server control
and audio WebSocket handshake. Browser audio worklet execution, TLS
deployment, physical iPad playback and real LAN latency are not validated.
5000 calls per mode with both AF filters enabled (compute only):
contest p50/p95/p99/max 0.0213/0.0250/0.0437/0.1605 ms;
normal 0.0230/0.0361/0.0657/2.5336 ms.
