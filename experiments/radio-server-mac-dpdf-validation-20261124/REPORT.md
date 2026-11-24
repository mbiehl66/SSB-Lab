# Mac IC-7300 radio-server validation

**Date:** 2026-11-24
**Branch:** `feature/low-latency-radio-server`
**Result:** Hardware and local browser paths verified. The flexible 60 ms contest
latency target and sustained loss-free operation are not met.
Intelligibility takes precedence over latency in both operating modes.

**Review correction (2026-11-24):** Targets, actual versus reference
buffer delay, diagnostic counter meanings, input-level limitations and ASR
scope were checked against the saved configurations, CSV, summary JSON and
evaluator source. Original measurements and test code remain unchanged.

## Scope and safety

The test used the IC-7300 USB Audio CODEC input (device 5) and MacBook Pro
Speakers output (device 8). USB input carried a 12 kHz IF, so all server DSP
trials explicitly used IF demodulation at 12 kHz, USB sideband. Read-only CI-V
used `/dev/cu.usbserial-113110`. No CAT writes, tune commands, PTT, RF
transmit, or USB audio output to the radio were used. The server ran from the
feature branch; the separate `/Users/mbiehl/SSB-Lab-Modular-Test` tree supplied
the Python runtime and radio sample only.

The exact production DPDFNet8 and CNN-GRU VAD v7 models were used
(SHA-256 `cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37`
and `e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0`).
The measured DPDF signal offset was 2,654 samples at 48 kHz (55.292 ms).
Existing bands, blanking, VAD timings, and other DSP coefficients were
preserved. No radio PCM or sample audio is committed; only metadata, metrics,
transcripts, and experiment logs are saved.

## USB capture and block-size sweep

PortAudio reported input latency and the capture callback's ADC timestamp age
were recorded separately. Callback age is a same-host timing estimate, not a
physical acoustic loopback measurement. With DPDF and VAD enabled, all sweep
runs used the same contest candidate, 10 ms packets and 35 ms server buffer;
duration was 30 seconds per block size.

| Block samples | Reported input latency (ms) | Callback age p50 / p95 (ms) | DPDF late packets / missing samples | Playback underruns |
|---:|---:|---:|---:|---:|
| 64 | 10.667 | 6.076 / 10.744 | 0 / 0 | 0 |
| 128 | 10.667 | 6.751 / 10.758 | 0 / 0 | 1 |
| 256 | 10.667 | 8.092 / 10.756 | 0 / 0 | 0 |
| 512 | 10.667 | 10.738 / 10.769 | 0 / 0 | 0 |
| 1,024 | 21.333 | 21.406 / 21.442 | 0 / 0 | 318 |

There were no input overflows, expired capture packets, dropped DSP-worker
blocks, or VAD deadline misses in these 30-second runs. At 1,024 samples the
audio output ring underruns frequently, despite clean capture and model
counters. That block size is unsuitable for this local playback path. The
full measurements are in `trial-metrics.csv` and `runs/block_*/`.

## Configuration screening and sustained trials

Eight 60-second configurations ran capture, raw and processed WebSocket probes,
server DSP/VAD, local playback, and process monitoring concurrently. Contest
10 ms async candidates A/B/C had no packet, worker, DPDF, or VAD losses in the
screen; each had two playback-ring overruns and no underrun/gap. Normal A had
no counted continuity event; normal B had one playback-ring overrun; normal C
had 3 aggregate expired packets, 13 DSP-worker drops, 5 discarded neural results,
one VAD miss/late result and one playback underrun. The 20 ms baselines had
worker drops (contest 32; normal 4); the contest baseline also had 36 processed
packet gaps and 7 playback gaps. The full table is `trial-metrics.csv`.

Three 10-minute runs show why the short screens do not establish reliability:

| Run | Raw missing | Processed missing | Aggregate expired / evicted | DSP worker drops | DPDF late packets / missing samples | VAD missed / discarded | Playback underruns / gaps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Contest A, 10/30 ms | 4 | 26 | 4 / 0 | 22 | 0 / 0 | 0 / 2 | 9 / 9 |
| Contest B, 10/24 ms | 12 | 41 | 10 / 2 | 31 | 1 / 224 | 0 / 1 | 5 / 7 |
| Normal B, 10/25 ms | 1 | 5 | 2 / 1 | 4 | 4 / 48 | 1 / 0 | 2 / 2 |

The old server's expiry/eviction counters aggregate capture-side and
subscriber-side events; they cannot be assigned exclusively to USB capture.
VAD results discarded during stream reset are not missed control deadlines.

PortAudio output-device underflows remained zero; the playback underruns above
are application ring-buffer events. Contest B's 224 missing DPDF samples were
one 4.67 ms dropout run. Normal B's 48 missing samples were 1 ms. These are
not zero-loss results. With the browser waterfall client connected for 60
seconds, the sampled counters recorded 8 DSP-worker drops, 14 late DPDF
packets, 5,696 late samples and 5,456 missing samples across five dropout
runs, one VAD miss/late result, and 4 local playback underruns. The browser run was the same trial used to verify
waterfall UI, audio playback, and CI-V state.

Worker generations reset some diagnostic counters after a processing
discontinuity. `summarize_trials.py` accumulates DPDF monitor totals by
generation and retains worst observed worker/inference latency from each
state sample, so the CSV does not report only the final post-reset counters.
These are sampled, non-atomic diagnostic observations, not guaranteed exact
lifetime totals. In particular, Contest B's accumulated played-sample
denominator (33,594,880) exceeds the nominal 28.8 million samples in a
600-second stream; a generation/monitor sampling mismatch is possible.
Do not use that denominator to infer an exact dropout percentage.

Input-level limitation: the final state of Contest A and Normal B sustained
runs reports demodulated RMS and input peak at -140 dB; Contest B reports
RMS -84.48 dB and peak -140 dB. The browser trial also ends at -140 dB.
These final snapshots do not establish that the input was silent throughout,
but representative continuous speech/noise load was not demonstrated.
Log and verify signal levels throughout future hardware trials.

## Latency requirement

The agreed contest target is 60 ms end-to-end, flexible when needed to
preserve intelligibility; normal target is 150 ms. The trained checkpoint's
measured backend signal delay is 55.292 ms, including its existing conversion
and startup alignment. Add the actual scheduling buffer, not the reference
buffer used for virtual startup-state compensation:

| Sustained configuration | Actual scheduling buffer | Model + scheduling signal delay |
|---|---:|---:|
| Contest A | 30 ms | 85.292 ms |
| Contest B | 24 ms | 79.292 ms |
| Normal B | 25 ms | 80.292 ms |

The 30/50 ms virtual reference buffers do not add their full duration to the
shorter physical signal path. These partial delays exceed 60 ms for both
contest candidates before acquisition, demodulation, transport or playback.
Normal mode may fit within 150 ms, but physical end-to-end delay and loss-free
operation have not been established. Neither target is certified. Do not
degrade intelligibility to meet a latency target.

## Local browser, CI-V, and recovery

The browser client at `127.0.0.1:8765` connected to the server, displayed a
live waterfall over the 3.5–4.0 MHz scope span and showed read-only CI-V state
at 3,642,600 Hz. Browser audio playback started and stopped successfully.
This localhost trial ran 60 seconds; it is not an iPad or LAN test.

An interruption/reconnect exercise received 1,875 raw and processed packets
in each 10-second phase. Raw had no gaps; processed had one packet gap during
the digital-mode phase, and none before/after. Applied mode transitions were
SSB → digital → SSB. This recovery test covered signal-mode policy only; it
did not test decoding.

The existing built-in DeepCW single/multi-channel decoder is now attached to
the server capture tap. It consumes demodulated AF on a dedicated 128-block
queue before speech suppression; the thin client only selects the mode and
renders text returned by the server. A 30-second real-time replay of the
user's `Morse on HAM radio 170805.mp3` recording through capture, DPDF, VAD,
and the decoder dropped no digital-feed blocks and raised no decoder error.
The 3,000 DPDF and 300 VAD jobs completed without queue overflow or VAD
deadline miss; the neural monitor recorded one 64-sample (1.33 ms) dropout.
The multi-channel decoder emitted fragments labelled 1,863 and 2,062 Hz.
This recording has no human transcript, so the fragments do not establish
decode accuracy. Reproduction helper and full counters are in
`validate_digital_sample.py` and `digital-sample-results.json`. RTTY/PSK/Olivia
fldigi integration and live over-the-air CW decode remain open.

## ASR screen

The actual paced `LegacyPipeline` (contest 10 ms/24 ms DPDF, 30 ms reference,
VAD enabled) was compared with raw audio on one `LibriSpeech test-clean` utterance from each of 12 speakers. The same local Faster-Whisper
`base.en` model and CPU/int8 decoding settings scored both streams against
human transcripts: 249 reference words, pooled WER 24.10% raw and 4.42% DPDF.
This is descriptive only. At the utterance level, DPDF improved 2 clips, left
5 unchanged and worsened 5; a speaker-cluster bootstrap interval for the
pooled WER change was wide and included zero (−71.49 to +3.04 percentage
points; 50,000 paired resamples of the 12 one-utterance speaker clusters).
One short utterance accounts for 53 raw edits, so the pooled change is highly
sensitive to that clip. This 12-clip screen does not establish general
intelligibility or justify changing production settings. It is not the prescribed weighted
WRR evaluation: the clean utterances were not tested at the five specified
SNRs, beam size was 5 rather than 1, and the code returns only the first
input-duration output samples, discards its flushed delayed tail, and does
not align the scored interval or apply the activation + 0.5 s cutoff.
These methodological differences preclude using the ASR scores for profile
selection. Scores and method
are persisted in `asr-pooled-summary.json`; paired transcripts and clip-level
scores are in `asr-results.json`.

For the user's 30-second British 40 m recording, raw-audio ASR was used only
as a pseudo-reference because no human transcript was available. DPDF ASR
scored 17.89% WER against that pseudo-reference; this is not a valid WER or a
claim of degradation. The recording's hash and transcript pair are saved in
`asr-results.json`; no audio is copied into the repository.

## Code and validation

This change adds bounded rolling processing-latency summaries and queue
capacity/depth telemetry for capture DSP, scheduled neural inference, and VAD.
It also connects the existing DeepCW single/multi decoders to an independent
server-side pre-enhancement audio tap and thin-client text controls. It does
not change existing DSP algorithms, coefficients, or production defaults.
The exact production-checkpoint test run passed **50 tests**, including
bounded decoder queue, pre-enhancement audio tap, and digital control/text API
coverage. The experimental runtime profile remains opt-in.

The broader migration is incomplete: fldigi-backed digital modes, LAN/iPad
testing, acoustic loopback latency, and loss-free sustained operation remain
open. Do not mark contest latency compliant or
change DSP quality settings from these results. Reproduction commands, exact
candidate settings, raw state histories, process samples, and per-run JSON
are retained in this directory.
