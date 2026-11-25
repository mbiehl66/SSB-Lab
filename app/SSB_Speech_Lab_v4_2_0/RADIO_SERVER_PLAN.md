# Standalone radio server — experimental phase 1

## Governing optimization requirements (2026-11-24)

These current user-specified limits supersede conflicting latency allowances
in earlier phase reports. Intelligibility is paramount in both modes. Minimize latency
only in relation to its effect on intelligibility, not as an independent
reason to sacrifice useful speech information.

| Mode | Primary objective | Secondary objective | End-to-end RX latency target |
| --- | --- | --- | --- |
| Normal | Maximize intelligibility | Reduce latency as far as reasonably possible without compromising intelligibility | 150 ms |
| Contest | Preserve intelligibility | Aggressively reduce latency up to the onset of meaningful intelligibility degradation; do not intentionally cross that boundary | 60 ms (flexible; 50 ms desirable) |

The flexible 60 ms contest target and 150 ms normal target apply to the complete receive
path, including radio/USB acquisition,
IF demodulation, filtering, noise suppression, transport, buffering and
client playback. Neither target has been verified acoustically. If no
configuration meets both objectives, report the trade-off rather than
silently reducing intelligibility or declaring latency compliance.

### Selection and evaluation protocol

- Compare candidate configurations against the best established intelligibility
  reference, using identical speech/noise clips, SNRs, transcripts and ASR
  settings. Use paired WRR comparisons by SNR and noise type (WRR=(N-S-D)/N), including
  regular radio, solar and furnace interference. Include unsuppressed
  references and previously validated settings; do not presume more
  suppression improves intelligibility. Use held-out clips for validation.
  The user-approved SNR weights at -10/-5/0/+5/+10 dB are 5/32.5/32.5/20/10%.
  Report WER and deletion rate as secondary measures. Measure actual filter
  activation on aligned samples and start the scored interval 0.5 s later;
  do not treat startup padding or nominal enable time as activation.
- ASR-derived WRR and WER are proxies for human intelligibility. Supplement with listening tests
  (especially call signs, numbers, short exchanges, speech onsets and
  listening fatigue); report noise suppression and artifacts separately.
- Report uncertainty in paired differences (e.g., clip-level paired
  bootstrap, clustered by speaker/recording where appropriate). Do not
  equate nonsignificance with equivalence. No numerical acceptable WER loss
  margin is established by the user; report the empirical quality/latency
  frontier and uncertainty before adopting a margin or changing defaults.
- Normal: choose the best supported intelligibility configuration, then
  reduce latency among configurations preserving that performance.
- Contest: seek the lowest latency near the empirical onset of meaningful
  intelligibility degradation. Retain higher-quality configurations at
  or beyond 60 ms when necessary to preserve readability; do not force a shorter STFT,
  lower-quality neural model or suppression bypass solely to meet the
  flexible latency target. Evaluate DPDFNet, conventional and other
  available engines on the same basis.
- Measure physical end-to-end latency and median/p95/p99/max, audio
  discontinuities and buffer drops under representative local and LAN/iPad
  loads; use component timings to diagnose, not certify compliance.
- Keep radio DSP and decoding on the server, including in contest mode.
  Client-side work is limited to playback, buffering/sample-rate matching,
  visualization and controls. Preserve the existing tested DSP algorithms
  and configurations until comparative testing supports a change.

This is a requirements update. Runtime profile constants and existing tests
are not changed here. Historical measurements and earlier phase conclusions
remain unchanged; use the flexible 60/150 ms targets for new validation.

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
still necessary for full latency verification. Do not claim a 60/150 ms pass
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

## Phase 4 — unchanged conventional worklets on the server

Requires Node.js on the host (tested with Node 22). Existing generated
front_end_worklet.js and live_worklet.js are reused without modification.
The headless shim processes 128-sample render quanta. A bounded serial
worker executes DSP outside the HTTP event loop. Raw PCM remains independent;
errors stop the processed stream and appear in /v1/state, rather than
silently substituting unprocessed audio. Optional browser static AF filters
are downstream of the legacy DSP and default to off.

    python -m ssb.radio_server.server --device N --input if --mode contest --legacy-dsp conventional

Use --input af for AF USB output; specify --serial and HTTPS/token for LAN
as above. --legacy-dsp front runs the classic or V3 blanker/front end
without STFT suppression. --dsp-settings takes a trusted local JSON file
containing {"params": {...}, "notches": [...], "solarComb": false}.
Contest forces classic blanking and 1024-point STFT; normal uses 2048.
Default conventional settings are worklet defaults, not an optimized
SNR-specific profile. Browser control of legacy settings, automatic tone/
solar/furnace trackers, final RMS/limiter, VAD, neural engines, decoders
and TX still require migration. The existing browser UI remains unchanged.

14 local tests passed (0.641 s). Both generated bundles were reproduced
byte-for-byte from archive plus current repository sources and verified
against Git hashes (front 91ba8aca877cd1802a1635fbcf57c3f9725a9269,
live 1e96b9e44ee86e4628785d4fdd892d222e4a66ff). On 29.9947 seconds of
real British 40m radio AF (uploaded SSB Recordings.zip, 7157 kHz, 2021-11-28;
ffmpeg mono 48 kHz f32le), the first 4 seconds gave exactly equal output
for 128 versus 256/512-sample input blocks in all six cases. This is
partition invariance, not a browser-vs-Node cross-runtime equivalence test.

| DSP | Mode | Blocks | p50 ms | p95 ms | p99 ms | Max ms | Over block duration |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Classic front | Contest | 5624 | .067672 | .1622635 | .31546875 | 6.80786 | 1 |
| V3 front | Normal | 2812 | .121839 | .22886005 | .60334777 | 6.644975 | 0 |
| Spectral | Contest | 5624 | .217774 | .35028 | .5139208 | 6.74083 | 1 |
| All three | Contest | 5624 | .348251 | .47767685 | .77908269 | 7.123178 | 2 |
| Spectral | Normal | 2812 | .387079 | .5367209 | .88382425 | 9.280693 | 0 |
| All three | Normal | 2812 | .580781 | .8085118 | 1.50085454 | 11.592068 | 1 |

Processing times include Python/Node IPC, not real-time acquisition, worker
queue, IF, network or playback. The conventional dry impulse delay is
1023/2047 samples (21.3125/42.6458 ms). V3 nominal lookahead 12 ms.
No USB device is exposed in the execution container. No measured total
latency or WER claim. Reproduce with benchmark_legacy.py and a mono
48 kHz little-endian float32 file.

## Phase 5 — Mac hardware receive validation (2026-11-24)

The attached IC-7300 is now validated as a CoreAudio input (`USB Audio
CODEC`, device 5), and the existing read-only CI-V driver opened
`/dev/cu.usbserial-113110` and returned the current VFO/mode. No tuning or PTT
commands were used. Native local playback used MacBook Pro Speakers (device 8).

A 12-second contest-profile block sweep was run at 64/128/256/512/1024
samples. No capture packet gaps or PortAudio input overflows occurred. Estimated
ADC-to-callback medians were 4.415/5.747/8.435/13.823/24.499 ms. The local
playback software buffer had 0/0/0/1/563 underruns respectively, with no
playback sequence gaps or PortAudio output-device underflows. The 1024-sample
packet cadence is incompatible with the current contest playback buffer
targets; see
[hardware report](../../experiments/radio-server-hardware-20261124/REPORT.md).

The unchanged conventional DSP worker was also run with AF input at contest
256 and normal 512 samples. Both worker queues reported zero drops, with no
capture overflow, eviction, or expiry. Playback had 0 contest and 1 normal
underrun. The nominal DSP delays are 21.333 ms and 42.667 ms respectively.
These measurements do not validate the 60 ms/150 ms end-to-end targets;
no physical loopback measurement, ten-minute run, LAN/iPad, or waterfall-load
trial was made. Avoid interpreting callback-to-client timing as acoustic
latency.

Remaining work: resolve large-block playback priming, perform long-duration
physical latency and drift measurements, test LAN/iPad and waterfall/CAT load,
and continue evaluating remaining trackers, neural inference, final level
control, VAD, and digital decoders for server integration. Preserve existing
DSP settings until equivalence and audio quality are measured.

## Phase 6 — runtime profiles, furnace tracking and processed diagnostics

The runtime profile now carries an explicit mode identifier and the revised
60/150 ms targets. Native/browser clients select buffer policy by mode,
not the target number. Capture defaults and DSP algorithm settings remain
unchanged; this is not a claim of latency compliance.

The diagnostic probe now accepts --stream processed to measure the actual
/v1/listen stream (default raw). The original acquisition timestamps are
retained: processing/transport age is measured but fixed algorithm delay
and output-device delay are not. Early stream closure is reported.

Optional headless furnace tracking reuses the original FurnaceCombTracker
(Git blob ced9d11aee60d7498e095ca25dd18ff43c0491a6) and notch bank.
The causal spectrum tap uses a 4096-point periodic Blackman FFT and
magnitude smoothing .2, every 384 samples, on AF before DSP. It does not
buffer the listening path; exact browser-analyser equivalence is untested.
Enable via trusted local --dsp-settings JSON, e.g.:
    {"furnace": true, "furnace_floor": 800, "params": {"enable_notch": true}}
The tracker is off by default and rejects manual/static notch combinations.
The 800 Hz speech protection floor is retained; 120/200 Hz are explicit
alternatives. Server state reports detected notches. Browser control,
solar/automatic tracking, output restoration, neural engines remain pending.

18 Linux unit tests passed (0.915 s); both changed JS files passed syntax
checks. Furnace regression checks sample-clock cadence, block invariance,
tone detection/protection and config rejection. Processed probe test checks
both endpoints, sequence gaps and early closure. Furnace performance on
the two uploaded furnace recordings (48 kHz mono, 18.155/14.805 s, front
engine only, blanker/bandpass off, notch .7, exclude first second for RMS):

| Recording | Block | RMS reduction dB | Median on ms | p99 on ms | Max on ms | Over block |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Furnace Noise 1.mp4 | 256 | 1.757 | .508 | 1.593 | 4.529 | 0 |
| Furnace Noise 1.mp4 | 512 | 1.757 | .750 | 2.699 | 4.920 | 0 |
| Furnace noise 2a.mp4 | 256 | .941 | .543 | 2.090 | 5.862 | 1 |
| Furnace noise 2a.mp4 | 512 | .941 | .786 | 3.577 | 21.560 | 1 |

No WER or listening evaluation, real-time hardware or LAN validation was
conducted. Do not treat RMS reduction as intelligibility improvement.
Outliers motivate sustained loaded tests. Benchmark source:
benchmark_furnace.py, raw data in the phase 6 measurements JSON.

## Phase 7 — solar and automatic notch tracking

Existing solar and furnace trackers and the automatic notch algorithm extracted
from interface.html liveScan now run in the headless worker. The original
browser application is unchanged. Solar and furnace can be enabled together;
automatic single-tone tracking is exclusive with comb tracking. No static
notch list can be combined with automatic tracking yet. Default off.
Trusted local --dsp-settings example:
    {"solar":true,"furnace":false,"auto_notch":false,"solar_margin":0,
     "params":{"enable_notch":true,"notch_threshold":14}}
Analysis cadence is sample-clock based: solar 32768 FFT / .55 smoothing /
100 ms scans; auto 16384 / .78 / 100 ms; furnace 4096 / .2 / 8 ms.
Analysis uses past audio, not a listening delay line. Browser analyser
equivalence is not established. Merge and detection logic are preserved.
The automatic detector is extracted into a separate file on the server;
the legacy UI still has its own copy pending UI migration.

23 unit tests passed in Linux (1.770 s), including solar lock on an amplitude
modulated synthetic comb, automatic tone suppression and eventual retirement,
combined tracker state and spectrum cadence. Constant-amplitude synthetic
comb did not lock in initial test; the existing quiet-energy criterion
requires variation. Auto retirement took longer than a 2.67 s silence
test with spectral smoothing; passed with an 8 s silence interval.
Exact current solar source verified by Git blob
dddb93feac4a9265969cf8440717694e2c751af2. No algorithm threshold changes.

Actual solar recordings (ffmpeg 48 kHz mono f32le), front engine, blanker
and bandpass off, notch strength .7:
| Recording | Block | RMS reduction dB | First lock s | Median on ms | p99 on ms | Max on ms | Over block |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Solar noise 1a.mp4 | 256 | .000045 | none | .0905 | 3.4766 | 9.1967 | 16 |
| Solar noise 1a.mp4 | 512 | .000045 | none | .1320 | 4.8153 | 9.3696 | 0 |
| Solar noise 2a.mp4 | 256 | .7368 | 3.104 | .1335 | 7.7890 | 9.6471 | 18 |
| Solar noise 2a.mp4 | 512 | .7368 | 3.104 | .2154 | 9.3887 | 15.5511 | 4 |

Recording 1 (30.933 s) never locked; settled RMS reduction after 10 s
was .000024 dB. Recording 2 (4.267 s) is too short for a 10 s settled
estimate. The effectiveness of the migrated tracker is not established;
diagnose spectrum/calibration and compare with the browser reference before
retuning or enabling by default. Scans sometimes exceed block time;
move tracker analysis onto an independent bounded worker or optimize IPC
before deploying for contest use. No hardware, WER, or listening tests.
Output level restoration requires an aligned reference channel and remains
pending; neural DSP also remains pending.

## Phase 8 — independent interference analysis

Live LegacyPipeline now defaults to independent tracking when trackers are
enabled (still opt-in). LegacyDSP defaults to synchronous tracking for
deterministic offline comparisons; explicitly set "async_tracking":false
in local settings to override the live default. FFT history and tracking
logic execute on a separate thread and Node subprocess. The audio worker
submits sample copies and consumes latest notch updates; no scan is awaited.
An eight-block queue, 250 ms result age limit, generation invalidation and
reset on overload or input discontinuity prevent obsolete analysis from
accumulating. Stale or failed analysis clears its notch list; /v1/state
reports analysis counters/errors. The audio DSP remains separate from CAT
and transport. IPC reads and writes now have bounded timeouts.

27 local Linux unit tests passed (2.450 s), including deliberate blocked
tracker, saturation, stale result expiry, generation invalidation and live
tone detection. Both changed/new JS worker scripts passed syntax checks.
Paced 48 kHz AF replay, 256 samples / 5.333 ms, front only, blanker and
bandpass off, notch .7, one synchronous and one independent run per clip:

| Recording | Tracking | Median ms | p99 ms | Max ms | Over block | RMS reduction dB |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Solar 2 (4.267 s) | Sync | .267 | 8.204 | 13.081 | 25/800 | .7368 |
| Solar 2 | Independent | .268 | 1.865 | 4.250 | 0/800 | .7293 |
| Furnace 1 (8 s excerpt) | Sync | .635 | 1.675 | 7.321 | 2/1500 | 1.5769 |
| Furnace 1 | Independent | .457 | 1.861 | 5.360 | 1/1500 | 1.5761 |

Independent tracker dropped zero blocks in both tests; furnace had one
in-flight block at final counter snapshot. Analysis updates are applied on
subsequent blocks, so the output is not sample-identical to synchronous
processing. First active notch shifted 10.67 ms (solar) and 5.33 ms
(furnace). These are short paced software tests on Linux, not physical
radio, sustained load, or intelligibility tests. No claim of overall
60/150 ms compliance. Retest on Mac with concurrent DSP, CAT and scope.
Output worklet migration remains open: existing conventional processor
emits a second, aligned post-front-end channel; the adapter currently
discards it. Preserve that channel for matching rather than comparing
undelayed input against delayed output. The browser's separate compressor
and boost stage also require explicit treatment.

## Phase 9 — one automatic notch and mode-dependent protection

Ordinary automatic tracking selects at most one eligible tone, holds that
selection while eligible, and caps the actual worklet notch bank at one
even during handover. Solar/furnace combs retain their separate multi-notch
banks in SSB. No detection thresholds changed. Abrupt removal of an old
notch on handover may introduce a transient; listening validation pending.

The headless legacy DSP now accepts signal_mode "ssb" (default) or
"digital" in its startup JSON, independently of contest/normal. The thin
browser has a signal-mode selector; POST /v1/signal-mode requests the same
server-wide setting. GET /v1/state exposes requested and applied modes,
and physical notch count. Changes are applied at a DSP block boundary.
Digital mode suspends all automatic analysis (including comb trackers)
and clears their notches, invalidates pending analysis, and ignores stale
updates; SSB starts fresh acquisition. Explicit manual/static notches
remain available, and other DSP stages are not changed by this switch.
This is a protective policy, not modulation classification. Future digital
decoders must receive a dedicated pre-enhancement AF tap, and should wait
for mode application or use the independent tap during transitions.
Already queued processed audio and STFT history can still contain earlier
filtering. Other suppression stages may distort digital signals.

31 Linux unit tests passed (5.577 s). Four new tests cover one active
notch in both worklets with two test tones, zero notches and exact
sample pass-through after digital switch with other filters disabled,
reacquisition, forced handover, rejection of stale async updates, and
availability of explicit manual notches. Three changed JS files pass
syntax checks. No hardware, actual digital-mode decoding or browser UI
interaction tests were performed. The old browser-hosted application
remains unchanged. The one-notch cap applies to the new headless server.

## Phase 10 — RMS, DPDFNet and independent VAD (2026-11-24)

The headless worker now runs the unchanged generated output and neural
worklets. Conventional DSP retains its aligned post-front-end reference
channel; the neural worklet retains original dry/wet mixing and alignment.
Output worklet provides speech/classic restoration, LUFS, final band
limit and peak guards. No fixed lookahead added by that worklet. The
browser's separate 1.5x output boost and DynamicsCompressorNode are not
ported. Optional phase-3 static AF filters still follow the worklet and
can overshoot its peak bound; leave these off for neural trials.
Conventional/front output remains opt-in to preserve earlier defaults.
DPDF always enables output protection. Digital mode bypasses the output
worklet and DPDF enhancement, while preserving front-end/manual filtering.

Install the existing requirements-neural.txt; CNN-GRU additionally needs
PyTorch and trusted local VAD weights. No model download is initiated by
the new server DPDF adapter. Example local JSON:
    {"output":{},"vad":{"mode":"cnn_gru","model_path":"/path/to/vad_v7_cnn_gru.pt"}}
    python -m ssb.radio_server.server --device N --input if --mode normal --legacy-dsp dpdfnet --dsp-settings settings.json

Default checkpoint is the repository's existing 16 kHz fine-tuned file,
dpdfnet8_ssb_step1000.onnx, with dpdf_profile dpdfnet8. For other local
weights explicitly set dpdf_path and matching dpdf_profile. Native rate
metadata is checked against the profile. The original continuous FIR
converter and streaming model are reused, with complete reset of both
converter and model state on gaps/mode changes. The new adapter uses
20 ms packets, a provisional 30/50 ms contest/normal worklet buffer,
and rejects a buffer too short for capture packet scheduling.
dpdf_lag_samples optionally sets an explicitly measured checkpoint lag;
otherwise the existing adaptive correlation runs, including its startup
alignment uncertainty. Do not transfer a lag between models.
The inference runs within the existing bounded DSP worker; CAT and raw
stream remain independent, but inference can still overrun audio deadlines.

VAD modes webrtc, dual and cnn_gru run on a separate bounded thread,
using 100 ms aligned reference packets. Generation invalidation, queue
limit of two and result expiry avoid stalling audio or reusing stale
evidence. Dual agreement guides conventional noise PSD; CNN-GRU supports
the existing guarded RMS gain. VAD is optional, never a new audio gate.
Model load/reset is outside the VAD real-time tap. Settings and counters
are in /v1/state; new controls are not yet in the thin UI.

All 35 local unit tests passed with SSB_TEST_DPDF_PATH pointing to the
uploaded dpdfnet2_8khz(1).onnx and SSB_TEST_DPDF_PROFILE=dpdfnet2_8khz.
Node 22, dpdfnet 0.6.0 and ONNX Runtime 1.31.1 on Linux. Exact generated
worklets verified (output fd525abb1f192157e465053c5552691b67fe82ac;
neural 0b0578607c2de5c36f035e7394f31d0f9827cf75).
VAD source files verified against Git; the relevant existing
StatefulDpdfStream/_FirRate methods were reproduced locally, not the
entire neural_stream module. The repository fine-tune was not available
in the test container. VAD v7 weights came from the user's uploaded app
archive. All three VAD variants ran on real recorded AF.
 
8-second paced radio AF replay (48 kHz, classic blanker/bandpass on,
notches off), one run each:
| Engine | Block | p50 ms | p99 ms | Max ms | Over interval | VAD drops |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Conventional baseline | 256 | .317 | 1.010 | 9.354 | 1/1500 | n/a |
| Conventional + RMS + dual VAD | 256 | .432 | 1.889 | 7.946 | 1/1500 | 0 |
| DPDF + RMS + CNN-GRU | 256 | .388 | 4.763 | 18.046 | 8/1500 | 0 |
| DPDF + RMS + CNN-GRU | 512 | 3.288 | 7.845 | 29.330 | 2/750 | 0 |

No neural worklet missing samples or late packets were reported in those
two DPDF replay runs (sample-clock counters, not real hardware deadlines).
Wall-clock completion was late in 13/1500 and 4/750 blocks, respectively.
All outputs finite; VAD completed 79 packets in each enabled trial.
Eight one-second segments from first 10 s of the same AF recording yielded
a backend lag of exactly 2654 samples (55.292 ms) each for the uploaded
8 kHz DPDFNet-2 model, including 480 startup padding samples. Correlations
0.495–0.986. The worklet's 30/50 ms buffer is additional; the estimated
signal delays are 85.3/105.3 ms before radio/USB/client delays. This model
cannot meet the 60 ms goal with this architecture. Do not infer the
fine-tuned model delay from this measurement. Run benchmark_neural_output.py
on the actual Mac checkpoint and then measure physical loopback and WER.
RNNoise is deliberately excluded from further migration at user request.
No WER, hardware, sustained load, iPad or production checkpoint validation.

## Phase 11 — DPDF packet scheduling, production-checkpoint latency test

The user confirms that the 8 kHz model introduced objectionable distortion
at and above 2.7 kHz, motivating the trained 16 kHz checkpoint. Retain
dpdfnet8_ssb_step1000.onnx (Git blob e0ca594ecd3b9ff7908e0359da5a1ec3eb484bfa)
as the production reference. Never substitute the 8 kHz checkpoint to
satisfy a latency target. Intelligibility remains primary, even in contest
mode; report unmet 60/150 ms targets rather than accepting degraded speech.

Added experimental dpdf_packet_ms=10 or 20 and smaller scheduling buffers
(dpdf_buffer_ms), preserving the existing 20 ms model STFT, 10 ms hop,
weights, FIR filters, wet/dry and restoration settings. The conservative
schedule requires buffer samples >= packet samples + capture block - 1.
No change to the default 20 ms packet, 30/50 ms buffer or model.
API state now reports packet/buffer sizes. 38 Linux tests passed (8.062 s)
using the older uploaded DPDFNet-2 8 kHz checkpoint for technical regression
only. Actual native model output was sample-identical between 10 and 20 ms
packets over a 4.96 s radio AF clip. The aligned complete RMS output differed
slightly due to startup envelopes/gain state; no WER equivalence claim.

One paced 4.96 s replay per setting, VAD off, Linux, old 8 kHz model only:
| Packet / buffer / capture | p99 compute ms | Max ms | Over interval | Late completion | Model+buffer ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 20 / 30 / 256 | 7.364 | 10.149 | 29/930 | 33/930 | 85.292 |
| 10 / 16 / 256 | 4.580 | 9.207 | 4/930 | 7/930 | 71.292 |
| 10 / 14 / 128 | 3.129 | 10.023 | 25/1860 | 52/1860 | 69.292 |

No missing/late neural packets reported by sample-clock monitor. Three
one-second segments yielded consistent 2654-sample backend lag. Relative
RMS differences after alignment and skipping the first second were .688%
and .809% for the shorter-buffer configurations; 2.7–3.4 kHz difference
power relative to baseline power was .019% and .033% (NOT a measure of
absolute distortion or intelligibility). Both shorter configurations
still miss some wall-clock deadlines. No 16 kHz latency result: the GitHub
connector returned metadata but could not retrieve binary checkpoint bytes.
The actual checkpoint is required for quality/latency conclusions.

Run on Mac after pulling feature branch (from app directory):
    ffmpeg -i input_recording.wav -ac 1 -ar 48000 -f f32le input.f32
    python benchmark_dpdf_latency.py input.f32 --seconds 60 --normal --out dpdf_latency_results
The benchmark verifies the exact production model Git blob by default,
measures its own backend alignment, compares packetization and five paced
configurations, records incremental JSON and writes WAV files for listening
and WER evaluation. Optional --vad-model enables the same CNN-GRU on all
cases. The --allow-nonproduction switch is solely for engineering regression.
Do not promote a candidate until the production checkpoint is tested on
representative speech/noise clips and actual hardware; waveform difference
is not WER, and replay compute time is not end-to-end acoustic latency.
Inference remains in the serial DSP worker. Separate scheduling and ASR
comparisons, hardware loopback and LAN/iPad tests remain open.

## Phase 12 — exact trained 16 kHz checkpoint validation

Uploaded checkpoint matches production Git blob e0ca594ecd3b9ff7908e0359da5a1ec3eb484bfa.
38/38 tests pass with the actual model. Backend signal offset 2654 samples
(55.292 ms), identical for 10 and 20 ms packets, with sample-identical backend
output on the measured clip. 10 ms packets substantially reduce computation
bursts, particularly with independent CNN-GRU enabled. Full aligned output
not identical; paired ASR screen (4 speakers, 4 SNRs, 80 transcriptions)
found pooled WER 65.80 -> 64.66% contest and 62.93 -> 64.37% normal, with
heterogeneous per-SNR effects. No quality-equivalence claim, no default
changes. Contest candidate 10 ms / 16 ms / 256; normal 10 ms / 25 ms / 512.
Model + buffer signal delay 71.29/80.29 ms, excluding hardware/transport.
Retain trained 16 kHz reference; 60 ms contest goal is not met. Do not
sacrifice intelligibility to meet it. Full methods and measured numerical
observations: experiments/radio-server-dpdf16-latency-20261124/REPORT.md,
measurements.json, wer_paired_errors.csv. ASR pilot reproducible via
benchmark_dpdf_wer_pilot.py. Physical latency, expanded WER/listening tests,
long-duration reliability and separate inference scheduling still open.

## Phase 13 — expanded ASR and startup compensation

Completed 240 transcriptions (8 speakers, Gaussian/furnace/solar, -10/0 dB). Uncompensated 10 ms contest pooled WER unchanged at 52.92%; normal 52.63 -> 53.65%. No equivalence claim. Experimental reference_buffer_ms reproduces exact aligned baseline waveform in tested radio and noisy speech clips, with VAD/trackers off. All 40 tests passed. Details and paired scores in experiments/radio-server-dpdf16-expanded-20261124/REPORT.md and paired_errors.csv. No defaults changed; validate VAD interactions and actual hardware latency next.

## Evaluation metric clarification

WRR (excluding insertions) is the primary metric; WER and deletion rate are secondary. Confirmed operating weights at -10/-5/0/+5/+10 dB are 5/32.5/32.5/20/10%, summing to 100%. Do not report incomplete-grid weighted scores. Phase 13 rescored in experiments/radio-server-dpdf16-expanded-20261124/WRR_RESCORE.md. No runtime changes.

## Phase 14 — full five-SNR WRR and settling requirement

Completed 600 transcriptions, 120 matched conditions. Weighted WRR 71.73 raw, 71.21 contest baseline, 71.01 contest candidate, 71.44 normal baseline, 70.68 normal candidate. These are two-second warmup screens, with trackers/VAD off and no startup compensation. User requires adequate settling: at least 10 seconds noise-only before scored speech and check actual stabilization, especially solar acquisition; preserve same scored segment across comparisons and do not reset after warmup. Separate cold-start testing. No default changes or quality-equivalence claim. Details: experiments/radio-server-dpdf16-weighted-20261124/REPORT.md and counts.csv. Ten-second settled tests remain open.

## Deferred solar acquisition optimization (user request)

Finish DPDFNet evaluation first. Solar-comb tracking is substantially slower
to acquire than furnace tracking. Review the 32768-point FFT (682.7 ms
history at 48 kHz), 100 ms scan cadence, 18 persistent hits, quiet-history
criterion (at least 8 scans before quiet detection and 4 quiet hits),
frequency jitter threshold, lattice confirmation and lock expiry. The 18-hit
rule alone needs at least 1.7 s from first hit to eligibility. Shorter
acquisition windows or faster scans with time-normalized persistence,
coarse-to-fine acquisition, and bounded lattice search are candidates,
not validated changes. Faster overlapping scans do not constitute
independent evidence. Preserve speech/digital protection and verified-line
requirements; evaluate false notches, WRR, acquisition/reacquisition times,
attenuation and audio deadline misses on positive and negative controls.
Do not silently treat partial solo-tone activation as comb lock. Earlier
recorded solar 1 failed to lock and solar 2 is too short for sustained
speech evaluation. Obtain adequate contiguous noise recordings. No solar
thresholds or runtime defaults changed.

Activation measurement protocol supersedes the fixed ten-second warmup:
measure actual activation on each condition, add 0.5 s before scored
speech, distinguish activation from full stabilization, and report failures.
No startup zero padding may count as suppression. For DPDF backend use
aligned input/output and explicit sustained attenuation criterion; for
comb trackers report actual notch engagement and verified lock separately.

## Phase 15 — solar acquisition screening

264 offline profile/input observations. Best guarded experimental candidate first locked Solar2 in 0.70 s vs 3.10 s baseline; verified lock + 0.5 s cutoff 1.50 vs 4.20 s. Whole-record attenuation 2.88 vs 0.74 dB. No notches in 44 real speech cases (20 distinct speakers) or eight formant-weighted proxies, but false locks on six deliberately broad stationary harmonic stress signals. Solar1 never locked. No production changes, no WRR or hardware validation. Evidence and reproducible offline harness: experiments/solar-acquisition-20261124/REPORT.md. Revisit VAD/prior-aided acquisition after DPDFNet validation.

## Phase 16 — sample-clocked VAD and activation-based WRR

Experimental harness only. Actual CNN-GRU decisions at fixed reference-relative sample times (20 ms control deadline), virtual startup compensation. Initial six -10 dB comparisons and complete 15-condition five-SNR pilot (one utterance, three noise types) gave exact aligned baseline/candidate waveforms, including 9,718,320 identical samples in five-SNR pilot. 45 actual ASR transcriptions, 75 scores; weighted WRR unchanged at 71.76% contest and 71.53% normal within this one-utterance pilot. Exact backend activation+0.5 s cutoffs .8/.8/1.2 s. Paced 8 s tests reduced late DSP fragments, but two missed VAD deadlines and remaining audio processing overruns. Production guard remains unchanged; no inference about general WRR or physical latency. Results and harness: experiments/dpdf16-clocked-vad-20261124/REPORT.md. Next implement and validate timestamped asynchronous VAD and independent DPDF inference, then larger representative WRR with actual activation cutoffs. Solar deferred.

## Phase 17 — independent neural inference and timestamped VAD

Opt-in bounded independent workers, sample-clocked VAD, state diagnostics, reset generation and fail-latched dry fallback. 44 tests passed. Final candidate contest 10/30 ms/256, normal 10/35 ms/512, control deadline 40 ms. Both exact at 12 s; 30 s normal exact, contest 5 late packets (0.092% monitored missing samples), 0.815% relative RMS difference. Preserve earlier capacity-four overflow failure. Matched one-utterance control-delay WRR screen 20->40 ms +0.60 pp contest/-0.60 pp normal; no equivalence conclusion. No default changes. Actual Mac hardware, longer stress and larger paired recognition evaluation including timing misses remain open. See experiments/dpdf16-independent-inference-20261124/REPORT.md.

## Phase 18 — Mac IC-7300 production-checkpoint validation (2026-11-24)

USB Audio CODEC device 5 and read-only CI-V `/dev/cu.usbserial-113110` were
available. USB input was 12 kHz IF, so DSP trials explicitly demodulated IF at
12 kHz. MacBook Pro Speakers device 8 was used for local playback. No tune,
PTT, RF transmit, or radio USB output was used. Full methods, exact model
hashes, configs, trial data, and interpretation:
[`experiments/radio-server-mac-dpdf-validation-20261124/REPORT.md`](../../experiments/radio-server-mac-dpdf-validation-20261124/REPORT.md).

Five live DPDF+VAD capture-block trials (64/128/256/512/1024 samples) had no
capture overflow, worker drop, DPDF missing sample, or VAD miss in 30 seconds.
PortAudio reported 10.667 ms input latency for 64–512 blocks and 21.333 ms at
1024; same-host callback-age p95 was 10.744–10.769 ms and 21.442 ms,
respectively. The 1024-sample local playback path underruns 318 times in 30 s.
Eight 60-second configuration screens were generally cleaner than the
20 ms-packet baselines, but three 10-minute runs found occasional raw and
processed packet gaps, expired capture packets, DSP drops, late/missing DPDF
samples, VAD deadlines, and playback gaps. The browser waterfall and read-only
CI-V status were verified on localhost; no LAN/iPad client was tested.

With the production 16 kHz DPDFNet8 checkpoint, measured model signal delay
remains 55.292 ms. The 30 ms contest reference buffer gives 85.292 ms before
radio/USB/client playback; contest therefore cannot satisfy the flexible 60 ms
target with this model at the tested buffer. The 50 ms normal reference buffer gives 105.292 ms
before those other terms, but physical end-to-end latency is unmeasured and
long-run packet continuity is not yet loss-free. Do not alter the checkpoint,
DSP quality settings, or defaults to claim compliance.

A 12-speaker held-out LibriSpeech screen descriptively changed pooled WER
24.10% raw to 4.42% through DPDF; clip-level results were mixed (2 improved,
5 unchanged, 5 worsened), and the speaker-bootstrap interval was wide and
included zero. A 30-second user radio sample had only raw-ASR pseudo-reference,
so it provides no valid WER. Neither result establishes general intelligibility.

Added bounded latency and queue-depth telemetry; all 50 radio-server tests
passed with the exact local production checkpoint. DSP algorithms, weights,
coefficients, and production defaults were not changed. Remaining: physical
acoustic loopback and full 60/150 ms validation, LAN/iPad client, longer
loss-free stress, broader paired speech evaluation, and fldigi-backed
RTTY/PSK/Olivia integration. The SSB/digital mode-switch exercise verified
signal-mode policy only. Independent audio, CI-V, and waterfall processing
paths remain separate.

## Phase 19 — server-side built-in CW decode tap

The standalone receive server now feeds the existing DeepCW single- and
multi-channel decoders from a dedicated bounded queue. The tap is taken from
the shared receiver's demodulated AF before the legacy suppression/filter
pipeline, so digital audio does not inherit speech processing. Decoder work
runs off the audio/event-loop path. Queue capacity is 128 capture blocks in
the server; dropped feed blocks are counted in `/v1/state`. Browser controls
only select/start/stop decoding and display server-produced text.

This reuses the existing DeepCW algorithms and weights without parameter or
algorithm changes. RTTY/PSK/Olivia fldigi decoding is not yet attached to the
standalone radio server; these decoder endpoints expose no RF transmit, tune,
or PTT path. Recorded CW sample replay and live hardware CW reception are
separate validation tasks; an incoming CW signal was not available during the
hardware trial. A 30-second replay of the user's Morse recording through the
capture tap with DPDF and VAD active had zero dropped feed blocks; 3,000 DPDF
and 300 VAD jobs completed, with one 64-sample neural dropout and no VAD
deadline miss. It emitted text fragments at 1,863 and 2,062 Hz. The recording
has no human transcript, so this is a path and operation check, not a
decode-accuracy result. Regression coverage: 50 radio-server tests passed
with the production DPDFNet8 checkpoint.

## Phase 18 — scheduling and state continuity

Dedicated legacy DSP thread, bounded/coalesced delivery mailboxes, separate state backlog (80/120 ms) and unchanged default transport freshness (15/50 ms). Optional transport age, stage timing and loss/reset diagnostics. 12 targeted tests passed. 27 mock trials: no input loss/reset with new worker under 45 ms stalls; 50 ms transport age eliminates simulated delivery loss, but age reaches ~45 ms. Full model suite, real inference catch-up and remote playback not yet validated. Corrected Mac report in 8ccd80b. Details: experiments/radio-server-continuity-20261124/REPORT.md. Main and DSP quality settings unchanged.

## Phase 19 — bounded neural recovery and adaptive playback

Opt-in recover_inference and adaptive playback (native --adaptive-jitter, browser ?jitter=adaptive). Six new targeted mock/buffer tests and three existing worker tests passed; native/JS 1.28M sample parity exact. Causal simulation reduces interruption silence, but jitter increases occupancy and extreme contest case discards samples. Corrected invalid earlier stall/burst methodology; rerun corrected DSP stall sweep and actual checkpoint hardware fault recovery. 30–60 s screens, 2–3 min finalists, 10 min preferred configurations only. No production defaults or model changes. Details: experiments/radio-server-recovery-jitter-20261124/REPORT.md.

## Phase 20 — Mac recovery and adaptive playback validation (2026-11-24)

See [`experiments/radio-server-mac-recovery-jitter-20261124/REPORT.md`](../../experiments/radio-server-mac-recovery-jitter-20261124/REPORT.md) for methods and raw data. Full Mac regression: 65 passed. The 12 kHz IF sideband was verified LSB; the previously observed ~−85 dBFS USB-demodulated level was a sideband mismatch, while raw ADC and correctly demodulated AF were about −26 dBFS. Block sizes 64/128/256/512/1024 were swept on the actual USB CODEC without input overflow.

Actual DPDF inference delays (25/80/120 ms) and exceptions fired in the recorded-audio harness; fallback and single-fault recovery occurred without a receiver reset, while repeated exceptions caused extensive missing output despite bounded queues. Corrected DSP stall injections were confirmed. Causal adaptive playback retained bounded occupancy and generally reduced discarded source samples; the 80 ms contest case still incurred drops/underruns/overruns. Browser playback and waterfall were exercised on localhost only.

The four specified hardware profiles were screened. A 30-second live 3.983 MHz LSB voice-channel screen completed with no capture gaps, DPDF late packets, worker drops, neural faults, or adaptive-playback discontinuities. However, contest profiles with 30/50 ms transport age (both 30 ms neural buffer) developed late DPDF packets during longer confirmations, and normal 25/35 ms profiles had late output in their short screens. No profile qualified for a 10-minute trial; none is approved as a new default. The 55.3 ms DPDF alignment plus actual 30 ms scheduling buffer already exceeds the flexible 60 ms contest target before acquisition/playback. The normal path has more theoretical margin but was not loss-free. Acoustic end-to-end latency, actual LAN/iPad, and broader human intelligibility remain outstanding.

## Phase 20 — preserve recurrent state through short stalls

Opt-in dpdf_state_queue_packets (test 24; default 8), configurable restart warm-up (default 1200 ms), worker queue/CPU/wall timing, fast adaptive playback catch-up and read-only CI-V sideband following with manual override. Mock and real backend tests: 24-entry queue avoids 80/120 ms fault overflows and retains exact delivered packets; temporary deadline misses remain. Restart activation + .5 s source cutoffs .8/.8/1.1/.8 s; nine conditions fail attenuation-match criterion within 3 s. One warmed 1-thread run no misses versus 10 neural/1 VAD misses at two threads (short Linux trials). No defaults changed; no hardware, integrated server suite, LAN or WRR claim. Audit corrected targets and prior report. Details: experiments/radio-server-stall-resilience-20261124/REPORT.md.

## Phase 21 — bounded distributed neural-input shedding

Opt-in dpdf_gap_policy contiguous/stride3/stride4, default reset unchanged. Only shed expired work at capacity, preserve backend state, 60 ms guard after gap, 240 ms cumulative episode bound. Eight targeted tests pass. Actual 80/120 ms paced worker fault trials: stride3/4 avoid reset, skip 1/5 inputs versus contiguous 5/10, max unavailable interval 100–160 ms versus reset ~1.55 s. Equal-omission one-utterance weighted WRR screen favors stride3 by +2.92/+1.20 pp over contiguous; stride4 mixed. Prefer catchup on bounded larger queue; test stride3/4 only under actual overload. Focused 6–10 s Mac fault trials, no extensive hardware sweep. Full server and representative WRR unverified; no production change. experiments/radio-server-skip-recovery-20261124/REPORT.md.

## Phase 22 — Mac full-chain gap-policy fault validation (2026-11-24)

See [`experiments/radio-server-skip-recovery-20261124/REPORT.md`](../../experiments/radio-server-skip-recovery-20261124/REPORT.md), including raw Mac replay data and paired audio excerpts. The full radio-server regression suite passed (50 tests, 3 skipped). Thirty actual DPDFNet8/CNN-GRU trials ran through Capture, DSPWorker, IF demodulation, filters, scheduled DPDF/output DSP, and VAD using identical recorded speech/noise input. All 80/120 ms injected stalls were confirmed.

At queue capacity 8, reset policy hard-overflowed and restarted on all six trials, producing about 1.53 s of unavailable neural output. Contiguous, stride3, and stride4 avoided hard overflow/reset. At 80 ms, stride3/4 skipped one expired input and had about 100 ms fallback, compared with five skips and about 121 ms for contiguous. At 120 ms, all three skipped five inputs; stride3 had longer fallback (160 ms) than contiguous (126 ms), and stride4 was intermediate (140 ms). Repeating stride3 at capacity 24 avoided skips and inference overflow but caused more late results and downstream delivery expiration, particularly at 120 ms. The small one-utterance WRR and saved listening clips do not support a production-policy promotion. No defaults changed.

## Phase 23 — guard decision and recommended completion sequence

Retain experimental eight-packet queue, stride3 shedding, recover_inference=true, 60 ms guard and 30 ms neural buffer. Phase22 full-chain Mac results favor bounded eight-packet distributed shedding (no missing processed packets or receiver resets in six tested faults); 24 capacity did not reliably catch up. Phase23 15-condition matched guard experiment (90 transcripts) shows no consistent WRR benefit at 20/40 ms and potential exposure of pre-gap audio under fixed lag. No runtime defaults changed. See experiments/radio-server-gap-guard-20261124/REPORT.md. Avoid further exhaustive queue sweeps unless integrated tests identify a specific defect.

### Proposed release completion plan (not new user commitments)

1. **Complete receive integration**: permit scheduled DPDF/VAD to coexist with separately scheduled furnace/solar/automatic notch tracking; preserve existing settings and digital-mode protections. Verify filter ordering, state/reset boundaries and gain restoration; assess solar acquisition separately on adequate representative recordings. Test USB/LSB following and manual override on actual IC-7300; verify CAT/waterfall under load. Retain 8/stride3 experimental policy.
2. **Complete server-owned controls and thin UI**: restore existing useful operator functions (filter selection/parameters, mode and frequency, scope, audio levels, suppression, SNR/diagnostics, presets); configuration validation/persistence, runtime block-boundary updates; keep DSP modules separated from transport/UI. Existing prototype not a full replacement. No RNNoise migration.
3. **Digital modes**: validate single/multi CW with known transcripts and nearby offsets; connect PSK31/BPSK and RTTY decoder modules to the pre-enhancement server tap, preserving GPL obligations and validated PSK AFC correction. Determine whether any further modes are in scope before expanding. Ensure speech-only stages do not affect digital decoding; verify changes during live reception.
4. **Remote RX reliability**: actual Mac+iPad trusted LAN, adaptive jitter playback, reconnect, slow/multiple clients, waterfall and CAT contention, verify capture/processed/delivered/playback counters separately and physical latency with suitable loopback/reference. Measure complete output with representative speech, not only quiet input. Short screening then one preferred sustained run per mode. Select contest/normal profiles by established weighted WRR, artifact/fatigue and physical latency; no arbitrary intelligibility sacrifice. Release an RX beta when stable.
5. **TX and safe hardware ownership**: migrate existing user-required voice/digital TX path; single-owner authenticated PTT lease/watchdog, fail-safe unkey on disconnect, timeout and shutdown, prevent simultaneous transmitters; explicitly test local and remote TX into a suitable load before radiating. RX-only beta does not require TX, but full replacement does. Complete CAT serialization and lifecycle management.
6. **Package and finish**: reproducible dependency/model installation (Mac), device selection, startup/reconnect/shutdown, versioned configuration, regression suite, test matrix, documentation and rollback to original app. Keep original application available until acceptance. Promote defaults and merge only following representative validation and user acceptance.

Separate first usable RX release from full transceiver replacement. The priorities above reflect the existing project scope; UI details, additional digital modes and packaging choices remain to be agreed, not assumed complete.

## Phase 24 — scheduled receive-chain tracker integration

Asynchronous furnace/solar or auto notch now available with independent DPDF and CNN-GRU. One causal tracker snapshot and one raw-AF submission per capture block, generation resets and digital isolation, close lifecycle. Nonzero reference-buffer compensation remains unsupported with tracking. 16 targeted tests passed (8 new, 8 gap/stride). Actual-model/worklet 11 short paced synthetic IF trials: no analysis losses or VAD misses, no neural overflow; furnace neural deadlines still missed. Solar2 lock 3.115 s, final-second pre-neural attenuation 3.92 dB; solar1 no lock. Both trackers coexist in normal/contest, synthetic comb locks. No production defaults, thresholds or model changes. Solar acquisition refinement, representative paired WRR and actual Mac/LAN validation still pending. See experiments/radio-server-receive-chain-20261124/REPORT.md.

## Phase 25 — selective solar acquisition

User prioritizes solar-only specificity, not broad interference suppression. Prefer explicit solar_profile: fast60 when enabling solar in new receive chain; no automatic fallback to baseline. Keep baseline for compatibility and comparison. Real solar2 lock 3.1 → .7 s; solar1 unchanged/no lock. 150-run screen: 0/20 speech cases with unwanted notches, 0/8 vowel locks, 2/8 stationary harmonic locks (both 60 Hz), intentionally rejects 120 Hz-only combs. Additional two actual furnace recordings exact bypass with fast60. Serial full-chain fast60 locks ~.72 s without tracker drops/VAD misses; combined furnace case 64 missing neural samples. 20 targeted tests passed; no production defaults changed. Longer representative solar recording and paired WRR still needed; do not broaden solar to duplicate blanker/furnace. See experiments/radio-server-fast-solar-20261124/REPORT.md.

## Phase 26 — furnace specificity screen

Experimental persistent drifting-region gate (not integrated). Exact bypass on both solar recordings and stationary controls; furnace1 attenuation 2.08 → 1.58 dB, first notch 24 ms → 1.016 s; furnace2 no acquisition. Three-speaker/five-SNR isolated WRR off/baseline/selective 75.42/78.98/76.53. Do not promote candidate yet; need representative furnace recordings and full-chain quality comparison. Clarify solar2 fast60 actual median 40/max41 requested notches; furnace detector's 19 proposals are unrelated to solar notch count. See experiments/radio-server-furnace-specificity-20261124/REPORT.md.
