# Phase 17: Independent DPDFNet inference and sample-clocked VAD

2026-11-24. Experimental server code bf83c41c7f1b18d6a9a2fb8ed07cd2a79d2a6f7c. All eight changed/tested file blobs verified. 44 tests pass in 16.875 s with actual trained 16 kHz model. Linux CPU. Model SHA256 cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37; VAD SHA256 e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0. AF source SHA256 6c6e23f6bad36621ead3e73020ff42c8f9f1db4713baa42da084ba523d872f60. Exact model and speech enhancement coefficients unchanged.

## Implementation
Opt-in scheduled_neural selects ScheduledNeural in LegacyPipeline. One owner per recurrent model, bounded FIFO (final DPDF eight, VAD two entries including in-flight and completed results), generation invalidation on reset, no waiting for model inference on audio path. Overload/inference exceptions latch until reset (no silent omission of recurrent state); aligned dry fallback in existing worklet. This failure mode is audible loss of enhancement, not an acceptable steady-state solution. Timed VAD results applied at exact reference-relative sample boundaries, discard late results; existing VAD freshness timeout retained. /v1/state legacy_dsp.scheduler reports queue counts/errors, rejected packets, missed/late VAD controls, and worklet sample-level monitoring. VAD decisions are control timing, not audio buffering. Supports DPDF with fixed calibrated lag, 10 ms packets and interference trackers disabled; reference compensation restricted to prior fixed-band scope. Digital bypass/reset tested. No production default changes.

## Paced tests
Compare each paced asynchronous output to phase-16 offline 20 ms packet reference with SAME VAD control deadline (20 or 40 ms), fixed lag 2654 samples, reference buffers 30/50 ms, bandpass and classic/default blanker, RMS output, no trackers. Capture blocks 256/512; last partial block in 30 s normal test. Input availability paced; simulated block deadline not physical hardware. Initial 4 s runs and first 12 s runs used four-entry DPDF queue; final 12/30 s runs used eight. Four-entry normal 35 ms trial overflowed and lost enhancement for 64.71% of monitored samples (preserved failure). Eight-entry retry exact, but no isolated causal proof larger queue alone resolved it. See timing_counts.csv. Monitoring missingSamples excludes first second of enhancement; latePackets counts early as well. No silent omission of failed trials.

Final candidates: 10 ms packets, contest buffer 30 ms, normal buffer 35 ms, VAD control 40 ms. Both 12 s final trials exact. 30 s contest: 5 late packets, 1280/1390560 monitored missing samples (0.09205%), 0.81525% relative RMS waveform error, p99 2.455 ms, max 19.695 ms, 8/5625 late blocks, no overflow/VAD misses. Normal: 0 missing samples, all 1439280 aligned samples equal, p99 3.461 ms, max 18.031 ms, 3/2813 late blocks, no overflow/VAD misses. Model+buffer delays 85.29/90.29 ms before hardware. Contest no latency reduction over original 30 ms buffer; compute reliability improvement, but still packet misses. Normal saves 15 ms relative to original 50 ms. Do not promote until longer representative and Mac hardware trials.

## Quality: 20 versus 40 ms VAD control delay
Reconstructed all 15 phase-16 noise/SNR mixtures exactly (SHA256 verified), same one 18-word utterance, same 0.8/0.8/1.2 s activation+0.5 s cutoffs, same trained model and ASR, offline causal reference 20 ms packets. Thirty new ASR transcriptions (two modes per condition); 20 ms control scores reused from prior run. This comparison isolates control timing, not asynchronous dropouts or full operational signal quality. Weighted WRR 5/32.5/32.5/20/10%.

| Noise | Contest 20 ms | Contest 40 ms | Normal 20 ms | Normal 40 ms |
|---|---:|---:|---:|---:|
| Gaussian | 47.3611 | 49.1667 | 49.1667 | 47.3611 |
| Furnace | 88.4722 | 88.4722 | 84.8611 | 84.8611 |
| Solar | 79.4444 | 79.4444 | 80.5556 | 80.5556 |
| All | 71.7593 | 72.3611 | 71.5278 | 70.9259 |

Weighted WER 30.0463 -> 28.8426 contest, 30.9722 -> 30.9722 normal. Weighted DR 5.0463 -> 5.6481 contest, 5.8333 -> 5.0463 normal. One independent utterance, no general inference. Larger quality evaluation remains outstanding; no conclusion of equivalence.

## Reproduction
Copy experimental paced_vad.py, activation_wrr.py from phase 16 into the experiment directory (or set PYTHONPATH), copy vad_experiment_worker.js into temporary app's ssb/radio_server (not production), set PYTHONPATH to temporary app, AF_PCM, SSB_TEST_DPDF_PATH and SSB_TEST_VAD_PATH to local assets, OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1. Run CONTROL_MS=40 python bench_scheduler.py 30 contest 30 and normal 35. The script's late-block count uses simulated availability plus block duration; last partial block nominal period unchanged. Use control_wrr.py with phase-16 JSON directory, speech FLAC, model, VAD, ASR directory and noise PCM paths, --out fresh directory. Exact mixture hashes required. Full raw results, source, logs preserved in dpdf16_independent_inference_validation.zip.

## Decision
Retain opt-in scheduler, not defaults. Continue Mac real-device/long-run checks, larger paired five-SNR WRR including actual late/dropout behavior, investigate bounded automatic recovery from model faults and 20 versus 40 ms control timing before promotion. Solar acquisition deferred. Intelligibility overrides 60 ms target.
