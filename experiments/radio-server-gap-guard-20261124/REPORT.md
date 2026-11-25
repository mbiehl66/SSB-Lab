# Phase 23 — post-skip guard screen and completion decision

2026-11-24. Base 85384fbf8bb3f29d35bcb3443dd8f6ecf29a0b65. No DSP source or defaults changed. Preferred experimental recovery: 8 packets, stride3, recover_inference true, 30 ms neural buffer. Keep the existing 60 ms post-skip guard. Stop repeated isolated queue sweeps; evaluate again under integrated tracker/CAT/remote workloads.

Actual trained 16 kHz DPDFNet (SHA256 cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37) and same phase21 ASR evaluator (model SHA256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef). Actual DpdfPackets blob a5a01149f81e38eb2d4455bdaa0183c010d997aa; reproduced relevant FIR/native-rate streaming classes. Same phase21 18-word utterance, Gaussian/furnace/solar1, all five SNRs, activation plus .5 s cutoff, original mixture SHA256 checked for each of 15 conditions. Fixed every-third omissions (2 and 4 packets in 80 and 120 ms windows), preserve backend state, compare 20/40/60 ms output withholding. Complete aligned speech scored with beam 1 and established weights. 90 actual transcriptions; all 30 60-ms score records matched phase21 exactly. One combined run timed out after completing -10 dB; remaining SNRs ran separately, all 15 conditions complete. This is an offline backend and blend screen, not the full server or paced deadline measurement.

| Nominal disturbance | Guard | Weighted WRR | Weighted WER | Weighted deletion rate | Unavailable output |
|---|---:|---:|---:|---:|---:|
| 80 ms | 20 ms | 76.713 | 23.565 | 7.685 | 60 ms |
| 80 ms | 40 ms | 76.435 | 23.750 | 7.083 | 80 ms |
| 80 ms | 60 ms | 76.528 | 23.472 | 3.565 | 100 ms |
| 120 ms | 20 ms | 76.435 | 23.565 | 4.259 | 120 ms |
| 120 ms | 40 ms | 76.435 | 26.343 | 3.704 | 140 ms |
| 120 ms | 60 ms | 76.620 | 26.065 | 3.704 | 160 ms |

Short guards expose 40/20 ms of output that is inside the nominal post-gap alignment guard (not a measured count of corrupted samples). When skipping input, the model's internal sample history compresses while the external clock does not. Calibrated lag 2654 samples (55.292 ms), rounded up to six 10 ms packets, is a defensible conservative guard. Shorter guards offer no consistent WRR benefit; at 80 ms the 20/40 ms policies have higher deletion rates despite small WRR differences. No human listening or inference about equivalence from one independent speaker. Retain 60 ms; this interval is conditional on a skip and does not add steady-state delay. More elaborate timestamp remapping or subpacket validity is not a release prerequisite.

Reproduction: run guard_screen.py beside phase21 screen.py, its distributed JSONs, decoded noise, speech corpus and ASR directory. It uses the same model and dependencies. Original phase21 raw materials in phase21_gap_recovery_validation.zip; new raw JSON and runnable files in phase23_gap_guard_validation.zip, summary in this directory. The experiment uses the established offline harness; real-time and full-chain validation remain separate. See release-completion roadmap in RADIO_SERVER_PLAN.md.
