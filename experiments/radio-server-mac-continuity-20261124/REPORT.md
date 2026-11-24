# IC-7300 radio-server continuity validation

**Date:** 2026-11-24 · **Branch:** `feature/low-latency-radio-server` · **Source commit:** `5f665e218d691bb6942727fdbf80bd2f652b645b`
**Outcome:** Live USB/CI-V access and all requested configuration screens were verified. Sustained operation exposed neural-inference and playback-continuity failures. No production DSP settings or algorithms were changed, and no RF was transmitted.

## Hardware, safety, and models

CoreAudio enumeration required running outside the sandbox. It reported 14 devices. The selected input was `USB Audio CODEC` input index 5 (two input channels available; server captured channel 0); the selected output was `MacBook Pro Speakers` index 8. The server captured float32 mono at 48 kHz from the IC-7300's 12 kHz IF in USB sideband. The selected CI-V port was `/dev/cu.usbserial-113110`; VFO polling returned 3,642,600 Hz, and the scope WebSocket later returned 239 valid updates over 60 seconds.

The existing server startup sends CI-V commands to enable scope data. Frequency/mode writes, tune, PTT and RF transmit were not used; `--allow-tune` was omitted. Audio was sent only to the MacBook speakers. No radio PCM was saved.

The live DSP trials used the exact model files:

- DPDFNet8: SHA-256 `cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37`.
- CNN-GRU VAD v7: SHA-256 `e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0`.

Neural packets remained 10 ms; VAD control deadline remained 40 ms; DPDF alignment remained 2,654 samples (55.292 ms). Suppression, VAD, solar and other DSP settings were unchanged. Exact model metadata is in `model-validation.json`; per-run configs are in `configs/`.

## Signal-level telemetry change

The earlier Mac validation could not establish that sustained-run input remained representative. This run therefore adds bounded, read-only RMS and peak summaries to capture state. It measures the demodulated signal before DPDF, without changing the samples delivered downstream. The summaries accept signed dBFS values and retain a bounded 4,096-block window. A regression test confirms the measured path leaves samples unchanged.

Per-second histories in each run contain the rolling RMS/peak window summaries. The reported input-level range below is the minimum and maximum of the per-second RMS p50 values; it is not an RF SNR estimate or a saved waveform.

## Regression tests

The complete model-backed suite passed **59 tests** in 12.175 seconds. The full output and exact test command/environment are in `regression-tests.log`. Two earlier attempts without local-socket permission had failed only where `aiohttp` test servers could not bind; the elevated rerun passed all tests. The current full-suite result includes the new level telemetry tests and existing continuity, DPDF, VAD scheduling, capture, browser API, and DSP tests.

## Seven 60-second screens

Each screen used raw and processed probes, local playback, process monitoring, the exact model files, live 12 kHz IF, and CI-V. No screen stopped early. `trial-summary.csv` is a flattened view; complete one-second state history, final state, probe output, playback counters, process samples, request metadata, and logs are retained under `runs/<name>/`.

| Configuration | Mode / block | DPDF buffer / transport age / DSP backlog (ms) | Input RMS p50 range (dBFS) | Late DPDF packets | VAD missed / late | Receiver resets | Playback underrun / overrun / gap |
|---|---:|---:|---:|---:|---:|---:|---:|
| `contest_15` | Contest / 256 | 30 / 15 / 80 | −85.05 to −80.69 | 4 | 1 / 1 | 0 | 3 / 3 / 1 |
| `contest_30` | Contest / 256 | 30 / 30 / 80 | −85.31 to −80.56 | 15 | 1 / 1 | 0 | 7 / 6 / 2 |
| `contest_50` | Contest / 256 | 30 / 50 / 80 | −86.00 to −84.21 | 0 | 0 / 0 | 0 | 1 / 1 / 0 |
| `normal_25_50` | Normal / 512 | 25 / 50 / 120 | −85.53 to −84.59 | 0 | 0 / 0 | 0 | 0 / 0 / 0 |
| `normal_25_80` | Normal / 512 | 25 / 80 / 120 | −85.72 to −83.38 | 3 | 0 / 0 | 0 | 0 / 0 / 0 |
| `normal_35_50` | Normal / 512 | 35 / 50 / 120 | −85.31 to −84.95 | 0 | 0 / 0 | 0 | 0 / 0 / 0 |
| `normal_35_80` | Normal / 512 | 35 / 80 / 120 | −85.04 to −82.21 | 0 | 0 / 0 | 0 | 0 / 0 / 0 |

There were no CoreAudio output underflows, USB input overflows, or capture receiver resets during the screens. The 50-ms contest screen was cleanest, while 15 ms reduced freshness tolerance and 30 ms recorded more late neural packets. Normal 25/50 and 35/50 were clean during screening. Those short results did not predict sustained operation.

## Four 10-minute trials

The best two screen candidates in each mode ran for at least 600 seconds with all periods retained.

| Configuration | Input RMS p50 range (dBFS) | Late DPDF packets / missing samples | Neural queue overflow | VAD missed / late | DSP input evictions / expiries | Receiver resets | Playback underrun / overrun / gap | Processed-client p99 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `contest_15_10m` | −85.13 to −82.60 | 27 / 9,216 | 0 | 5 / 5 | 0 / 0 | 0 | 35 / 10 / 19 | 1.90 |
| `contest_50_10m` | −86.36 to −83.13 | 21 / 3,392 | 0 | 10 / 10 | 4 / 1 | 3 | 40 / 34 / 3 | 1.50 |
| `normal_25_50_10m` | −84.88 to −56.16 | 191 / 63,296 | 0 | 11 / 11 | 0 / 0 | 0 | 11 / 1 / 3 | 2.80 |
| `normal_35_50_10m` | −84.66 to −83.14 | 6 / **counter inconsistent after failure** | 1 | 9 / 9 | 0 / 0 | 0 | 14 / 1 / 3 | 3.90 |

The normal-35/50 neural worker reported `Inference queue capacity exceeded` after one 80.22-ms inference. The bounded worker then remained in its error state for the rest of the run. The associated cumulative monitor reported 23,081,424 missing samples, which is inconsistent with the packet totals after the worker latched; this value is preserved but must not be interpreted as audio duration. The queue overflow and persistent error are independently recorded and reliable.

Contest-50 had 23 state-only DSP blocks, four input evictions, one input expiry, three receiver resets, 21 neural late packets, and 40 playback underruns. Contest-15 had no receiver reset or DSP-input loss, but it accumulated 47 state-only blocks and 19 playback gaps. Normal-25/50 had no DSP-input loss or reset, but 191 late neural packets and 63,296 missing samples (about 1.32 seconds at 48 kHz). Normal-35/50 had the neural queue failure and nine VAD misses. None of the four sustained configurations was loss-free.

Capture and delivery remained comparatively fast. Across sustained runs, estimated ADC-to-callback p99 was about 8.45 ms for 256-sample contest blocks and 13.85 ms for 512-sample normal blocks. Same-host ADC-to-processed-client p99 ranged from 9.94–10.34 ms in contest and 16.63–17.72 ms in normal; callback-to-client p99 ranged from 1.50–1.90 ms and 2.80–3.90 ms, respectively. DSP processing p99 remained below 3 ms in these final windows, but rare maxima and neural queue failure were materially higher. Neural processing p99 was roughly 4.4–6.6 ms; its 80.22-ms maximum triggered the normal-35/50 overflow.

The DPDF signal delay is 55.292 ms. Add the actual configured scheduling buffer, not the virtual reference buffer: contest candidates add 30 ms (85.292 ms combined); normal-25/50 adds 25 ms (80.292 ms); normal-35/50 adds 35 ms (90.292 ms). Thus both contest candidates exceed the flexible 60-ms target before capture, transport, or playback. For normal-25/50, combining the 80.292-ms DPDF-plus-scheduling delay, 16.629-ms measured ADC-to-client p99, 32.667-ms final client-buffer occupancy, and 21.96-ms reported output-device latency gives an approximately 151.5-ms component sum. This is not an acoustic loopback measurement; stages may not add exactly, and the normal target is not certified. No virtual reference buffer was counted as physical delay.

The 1,024-sample sweep remains unsuitable for local playback based on the earlier validated block sweep: its 21.33-ms PortAudio input latency was followed by 318 playback underruns in 30 seconds. That earlier sweep also measured 10.67-ms reported input latency for 64–512 blocks, with no DPDF late packets at 64/128/256/512 and one playback underrun at 128. No additional 64/128 trial was justified here: the model-plus-scheduling delay alone already exceeds the contest target.

## Concurrent clients, slow reads, reconnects, and scope

The corrected 60-second local stress run used five concurrent audio client paths: fast raw, fast processed, local speaker playback, a processed client pausing reads for 150 ms every second, and a reconnecting processed client. It also polled the scope WebSocket and applied a synthetic 25% single-core CPU duty cycle. This is a localhost simulation; no LAN or iPad client was available.

- The slow client received 5,626 messages, no sequence gaps, p99 inter-arrival 139.66 ms, and up to 14 frames delivered within 1 ms after a pause. Fast clients were unaffected in the server counters; there were no DSP input evictions, neural overflows, VAD misses, receiver resets, or state-only blocks.
- Four reconnect phases each received 1,125 messages with no gaps.
- The scope WebSocket delivered 239 valid updates, all marked `ok`.
- Local playback had zero underruns, overruns, gaps, and CoreAudio output underflows. Final buffer occupancy was 32.7 ms; reported output latency was 21.96 ms.
- The controlled 25% CPU helper ran throughout. Server-process-tree CPU p50/p99/max was 38.2/44.8/47.1%; summed RSS median/p95/max was about 204/362/375 MiB. RSS includes shared pages.

The first stress attempt is preserved as `runs/normal_25_50_local_stress_failed_http_scope/`. Its scope probe incorrectly used HTTP GET against the scope WebSocket, producing HTTP 400; reconnect phases nevertheless each received 1,125 messages without gaps. `scope_poll.py` and `reconnect_client.py` were corrected, and the successful rerun is `runs/normal_25_50_local_stress_ws/`. The CPU-accounted repeat is in `runs/normal_25_50_local_stress_tree/`.

## Controlled stalls and playback-buffer investigation

**Subsequent audit (phase 19):** The DSP injection was never executed: `int(x[0])` is zero for every generated tone block. The DSP-stall findings below are invalid and superseded by a corrected harness awaiting a rerun. The event-loop injection is separate. The original burst simulation also scheduled some packets before generation, so its burst percentages are invalid as network evidence. Preserve these original observations for audit only. See `experiments/radio-server-recovery-jitter-20261124/` for the causal replacement. The new recovery and adaptive playback modes are opt-in.

`stall_sweep.py` ran three mock-DSP repetitions at each 10/25/45/80-ms stall for both event-loop and DSP-worker stalls. These tests exercise the actual bounded `Capture`, `LoopMailbox`, and `DSPWorker` code, but not the trained neural model or USB hardware.

- Event-loop stalls of 10, 25 and 45 ms caused no receiver reset or processed-mailbox loss. An 80-ms stall caused seven processed-mailbox evictions in each repetition, with no receiver reset or DSP-input eviction. This confirms transport/client delivery loss can remain separate from receiver-state loss.
- Mock DSP-worker stalls up to 80 ms caused no input eviction, expiry, or receiver reset with the 80-ms backlog setting. This does not contradict the live neural FIFO overflow: the mock worker performs a single delayed operation and has no neural inference result queue.

Both browser `player.js` and native `PlaybackBuffer` clear all currently buffered audio on a single sequence gap. A deterministic simulation using the current native buffer sizes (contest target/limit 12/25 ms; normal 30/70 ms) found that one missing 5.33-ms packet adds about 5.33 ms (contest) and 21.33 ms (normal) of silence beyond the missing packet itself, because buffered valid audio is also cleared and the ring must re-prime. A synthetic 35-ms pause every 20 packets caused repeated overruns/underruns, with about 90% silence under the contest buffer and 43% under normal. This severe pattern is a bounded simulation, not a LAN measurement.

The evidence supports investigating a bounded adaptive client jitter buffer and preserving already-buffered valid samples across a single packet loss. No playback code was changed: changing the output waveform requires the prescribed paired speech/noise mixtures and activation-aligned weighted WRR evaluation, which was not run. Keep client buffering independent from server DSP and cap any future adaptive growth; the current evidence does not justify promoting a new buffer setting.

## Recommendation and limits

Do not promote any screened profile as a reliable contest or normal default. Contest-50 had the fewest neural missing samples in sustained mode but still reset the receiver and produced 40 playback underruns. Contest-15 avoided resets but had 19 playback gaps and 27 neural late packets. Normal-25/50 had no inference overflow but missed over one second of neural output over ten minutes. Normal-35/50 encountered a latched neural FIFO overflow. Keep production model, suppression, VAD and solar settings unchanged; investigate why inference occasionally takes tens of milliseconds and define a bounded recovery policy before retesting.

No full weighted-WRR comparison was warranted because this work made no audio-waveform changes. The 60-second local scope/audio path and previous browser validation do not establish remote iPad performance. Acoustic loopback, an actual LAN client, long-running browser UI under load, actual RF capture overflow/disconnection, and speech/noise WRR remain untested. A real capture gap is covered by continuity unit tests, while the 10/25/45/80-ms stall sweep is synthetic.

## Reproduction and artifacts

Run the server-side suite with the runtime and model paths recorded in `model-validation.json`; the exact passing output is `regression-tests.log`. Recreate the seven screen configurations with `run_continuity_trial.py`; each configuration is in `configs/`. Raw trials are retained under `runs/`, and `summarize_trials.py` regenerates `trial-summary.csv`. `stall_sweep.py`, `client_jitter.py`, `reconnect_client.py`, `scope_poll.py`, `cpu_contention.py`, and `playback_jitter_sim.py` reproduce the controlled tests. Failure attempts are retained and identified rather than dropped.
