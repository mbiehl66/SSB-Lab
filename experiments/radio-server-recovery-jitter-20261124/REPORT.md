# Phase 19 — opt-in neural recovery and bounded adaptive jitter playback

Implementation fa1d53315c7a2a73a8ec5c0878a0ccf4e427c748. User requested staged, shorter hardware testing instead of 10 minutes for every configuration. Model, suppression algorithms, DSP coefficients, solar, existing playback defaults, and main branch unchanged.

## Inference recovery
Set recover_inference:true in an existing scheduled_neural DPDF config. The wrapper detects a latched inference fault, waits for the active call to finish and retries on fresh contiguous input (no blocking model reset on audio path), using .25/.5/1/2 s cooldown, capped at 2 s. Old-generation results are invalidated by OrderedWorker. DPDF output withheld for 57600 sample clocks (1.2 s) after restart; VAD output withheld for 4800 (100 ms). These are provisional engineering warmups, not measured post-fault settling times. Existing worklet aligned dry fallback and wet availability smoothing apply; no full receiver reset. Recovery counters under scheduler.neural.recovery and scheduler.vad.recovery. This handles returned errors and finite stalls, not a permanently hung inference call; it does not kill native threads. VAD freshness behavior remains unchanged.

Two targeted recovery tests with mock inference and injected overflow/persistent exception, plus three existing OrderedWorker tests, passed. The worker implementation was verified against the current repository source hash before patching; local telemetry dependency used a minimal LatencyWindow stand-in. No actual DPDF/ONNX or VAD integration test executed in this container (dependencies absent). Full Mac model-backed regression and deliberate real-model fault injection remain outstanding.

## Playback
Native opt-in --adaptive-jitter; browser opt-in /?jitter=adaptive. Python and AudioWorklet implement same bounded policy. Retain valid samples on short sequence gaps (<=2 equal-sized packets, <=960 samples, buffered audio present, no explicit discontinuity); zero-fill the missing interval only. Partial underrun emits available samples before silence and re-primes. Initial targets 12/30 ms, increase 8 ms per underrun to 60/120 ms; hard capacity 80/160 ms, trim oldest if exceeded. After 5 s of stable playback reduce target 1 ms per second. Occupancy feedback remains limited to +/-0.2% rate correction. Adaptation responds to underruns, not a predictive network estimator. No guarantee that all jitter bursts fit the hard cap. Counters track silence/filled/discarded samples, duplicate packets, unfilled gaps, underruns, overruns and target occupancy. Browser device rate conversion preserved.

Four adaptive playback unit tests passed. Four native/JS deterministic parity tests (contest/normal, 44100/48000 Hz, 320000 samples each) yielded identical float32 waveforms and counters. This ran JS under Node with a mocked AudioWorklet host, not Safari/iPad.

## Causal simulation
16 deterministic conditions: original/adaptive, contest 256/128 and normal 512/256 packet/render blocks; 20 s per trial; constant PCM=1; exclude first second from silence/occupancy summaries. Single missing packet at ~2.5 s, or pause delivery at 250 ms each second for 35 or 80 ms, then release only already generated packets in order. No early arrivals. Full summary CSV retained. This is an event simulation, not wall-clock network, speech, CoreAudio or browser latency evidence.

| Mode | Condition | Original silence ms | Adaptive silence ms | Adaptive occupancy p50 ms | Adaptive discarded samples (whole run) |
|---|---|---:|---:|---:|---:|
| Contest | steady | 0 | 0 | 10.77 | 0 |
| Contest | single missing | 10.667 | 5.312 | 10.46 | 0 |
| Contest | pause35 | 434.667 | 13.521 | 40.65 | 0 |
| Contest | pause80 | 1213.333 | 94.938 | 74.67 | 3840 |
| Normal | steady | 0 | 0 | 26.71 | 0 |
| Normal | single missing | 21.333 | 10.646 | 21.98 | 0 |
| Normal | pause35 | 32.000 | 17.104 | 42.35 | 0 |
| Normal | pause80 | 917.333 | 24.896 | 83.31 | 0 |

Silence count does not measure all losses: contest pause80 additionally trimmed 80 ms of queued samples and still had 20 underruns/20 overruns. Prior buffer does not record discarded sample count, so total loss comparison cannot be inferred from silence alone. Latency increases under disturbance. The parity traces are deterministic software tests, not speech quality measurements. No WRR tested, no profile promotion. Recovery and client changes intentionally affect waveform during faults, so paired activation-based weighted WRR with controlled loss and listening is still required.

## Audit and next steps
Corrected previous report: old DSP stall sweep never injected the intended DSP stalls (tone first sample always zero); corrected script counts process calls and asserts injection occurred. The corrected sweep has not been rerun here. Original noncausal burst simulation superseded by playback_causal.py. Prior observations preserved.

Run regression suite and corrected stall sweep, then real model injection of 25/80/120 ms and one-shot inference exception (confirm injection and recovery; no permanently hung native call). Include failures and measure recovery duration, actual dry fallback, original versus new client sample losses and occupancies. Use 30–60 s screens; 2–3 min finalist runs, only one 10 min preferred local configuration in each mode; one actual LAN/iPad test after local reliability. Stop early on latched errors after logging them. Verify representative input levels; prior -85 dBFS median is not representative speech. Do not trade intelligibility for the flexible 60/150 ms targets. Preserve actual activation + .5 s cutoff and weights 5/32.5/32.5/20/10. Solar remains deferred.

Reproduction: from app directory, PYTHONPATH=. python /path/to/playback_causal.py > new-results.json. Copy parity.py/parity.js into temporary app copy's root and run PYTHONPATH=. python parity.py; Node required. Run unittest discovery for test_inference_recovery.py and test_adaptive_playback.py. Run corrected stall_sweep_corrected.py with --out new file, --repeats 3. Never overwrite previous raw logs.
