# DPDF16: experimental signal-clocked CNN-GRU and activation-based WRR

2026-11-24. Production model e0ca594ecd3b9ff7908e0359da5a1ec3eb484bfa, SHA256 cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37. Actual VAD v7 weights SHA256 e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0; vad_stream.py and vad_model.py verified against Git blobs 5321de458b140486fc7d1d7f7338c75e1cba606b and 1861a7d389af1169ecad71e89bcc0f62ed0869be. Linux CPU, same Node/DPDFNet/ONNX runtime environment as phase 12, PyTorch 2.10.0+cpu. Experiment code commit a95689865239069dea5464a372eb717bf99a43cd, exact tested source hashes. No production changes.

## Method

Preserve baseline 20 ms model packets / 30 or 50 ms scheduling buffer as reference. Candidates use 10 ms / 16 or 25 ms, with virtual startup clock advancing RMS and wet/dry state. Fixed model alignment 2654 samples. Experimental worker is the previous legacy worker with only the prohibition of VAD in virtual startup removed, copied into a local test directory (do not replace production worker). Generate VAD frames at 4800-sample boundaries on the virtual reference clock, split rendering at frame and control-event boundaries, apply real CNN-GRU decisions 960 samples (20 ms) after frame completion. Offline replay computes synchronously but schedules causally, never using a future reference frame. Paced replay uses an independent single-thread executor, polls result at the deadline without waiting, skips late decisions, and aborts if inference backs up beyond one pending frame. This is an experimental scheduling model, not a production real-time implementation. The DPDF inference itself is still synchronous. VAD clock delay is control delay, not new audio buffering. The control age and missed decisions must be evaluated in longer tests, especially on noise-only and speech transitions.

## Offline equality

Six matched comparisons, one LibriSpeech utterance 1284-1180-0003, Gaussian/furnace/solar at -10 dB, preliminary backend cutoffs .8/.8/1.2 seconds. All 1,943,664 aligned samples and all 404 common reference-frame hashes and VAD decisions identical. Trackers disabled.

## Paced radio-audio test

First 8 seconds of the phase 4 AF recording; source af_test.f32 SHA256 6c6e23f6bad36621ead3e73020ff42c8f9f1db4713baa42da084ba523d872f60 (full file). One run per configuration, compared to offline reference for same configuration. All 384000 output samples per run identical to corresponding offline reference, even in two trials with one missed VAD control decision; this does not establish that late decisions are generally harmless. No missing or late neural packets in worklet sample-clock monitor. Audio processing fragments can be shorter than capture block because control events are rendered at exact sample offsets; late-fragment counts are not directly comparable with previous whole-block benchmarks. Completion compared to simulated availability plus one fragment interval, not physical sound output.

| Configuration | DSP p99 ms | DSP max ms | Late fragments | VAD decisions applied / missed | Successful VAD p99 ms |
|---|---:|---:|---:|---:|---:|
| Contest 20 ms | 9.064 | 15.387 | 414/1520 | 78/1 | 13.191 |
| Contest 10 ms | 7.399 | 12.848 | 98/1521 | 79/0 | 14.741 |
| Normal 20 ms | 12.967 | 29.343 | 115/800 | 79/0 | 13.981 |
| Normal 10 ms | 6.721 | 14.336 | 8/801 | 79/1 | 13.411 |

VAD compute timing includes successful decisions only (missed results excluded); no claim of hard 20 ms control reliability. No hardware, LAN or sustained-load test. Production compensation still rejects VAD.

## Activation-cutoff five-SNR pilot

Same single utterance (18 reference words; FLAC SHA256 e9850c58c0b066ec8eeceda7ded87ba42cb6823f69b935bfe5d3619c46fe166a), exact noise recordings and bandpass 250–2950 Hz. Gaussian seed 8; recorded noise prefix, no looping. Speech RMS .08; iteratively adjust noise amplitude to matched scored SNR and measure activation on the exact scaled noise-only prefix using the DPDF backend before front-end or RMS (not whole-chain settling). Compare aligned 100 ms windows: require >=1 dB attenuation for three consecutive windows and sustained through another 0.5 s. Speech onset at confirmed activation + .5 s. Cutoffs .8 s Gaussian/furnace, 1.2 s solar, at every SNR in this pilot. No dedicated interference trackers. Keep filter state through onset, trim only for measured delay. Actual CNN-GRU VAD, offline sample-clocked control as above.

15 matched conditions, 30 baseline/candidate waveform pairs; all 9,718,320 aligned samples identical, all common VAD input frames equal, all scored intervals exactly identical. 45 actual Whisper transcriptions (raw, contest baseline, normal baseline), with candidate scores reused only after exact scored-waveform equality; 75 condition/profile scores. Same ASR model SHA256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef, CPU int8, one thread per worker, beam 1, no ASR VAD, no previous-text conditioning. Weights 5/32.5/32.5/20/10%.

| Noise | Raw weighted WRR | Contest baseline and candidate | Normal baseline and candidate |
|---|---:|---:|---:|
| Gaussian | 46.5278 | 47.3611 | 49.1667 |
| Furnace | 75.2778 | 88.4722 | 84.8611 |
| Solar | 72.5000 | 79.4444 | 80.5556 |
| All (equal noise representation) | 64.7685 | 71.7593 | 71.5278 |

Weighted WER all: 35.2315 raw, 30.0463 contest, 30.9722 normal. Weighted DR all: 12.7315, 5.0463, 5.8333. Single utterance repeated; no independent-sample inference, no general comparison to larger previous pilot. Exact equality applies to tested signals and scheduled decisions, not unrestricted asynchronous operation. Do not interpret one-speaker WRR as production estimate. No human listening, actual hardware latency or full representative sample validation.

## Reproduction

Use a temporary copy of the app with exact source from feature branch. Copy vad_experiment_worker.js from this experiment into that copy's ssb/radio_server/ only. Set PYTHONPATH to app copy. Run paced_vad.py AF_F32 MODEL VAD --seconds 8; run activation_wrr.py SPEECH_FLAC CHAPTER_TRANS_TXT MODEL VAD WHISPER_DIR FURNACE_F32 SOLAR_F32 --workers 3 --out FRESH_DIR. Set OPENBLAS_NUM_THREADS=1 and OMP_NUM_THREADS=1. Both scripts take explicit local paths. Preserve original code and guards in the live app. Full JSON/transcripts/logs and initial equality script exported in dpdf16_clocked_vad_validation.zip.

## Decision

Strong evidence that the shortened scheduling buffer need not alter output in sample-clocked replay, not evidence of production timing reliability. Continue by implementing timestamped bounded VAD control delivery and independent DPDF inference, measuring missed deadlines with the trained checkpoint. Use activation +0.5 s cutoff and weighted WRR on the larger representative sample. Model+buffer delays remain 71.29/80.29 ms before hardware/network. Intelligibility takes priority; do not compromise it to achieve 60 ms. Solar acquisition optimization deferred. No runtime defaults changed.
