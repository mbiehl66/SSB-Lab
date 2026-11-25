# Exact trained DPDFNet-8 16 kHz checkpoint latency and ASR screen

2026-11-24. Tested source commit 516b280e7473dfd03dc239a8ad8759d4042281a0. Model blob and SHA-256 in measurements.json. Uploaded weights match repository weights exactly. Linux CPU; dpdfnet 0.6.0, ONNX Runtime 1.31.1, Node 22; OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1. Relevant StatefulDpdfStream/_FirRate source reproduced locally; generated worklets and changed adapter hashes verified in previous phase. 38/38 tests passed in 10.307 s with SSB_TEST_DPDF_PATH and SSB_TEST_DPDF_PROFILE=dpdfnet8.

The 16 kHz model has a 2654-sample (55.292 ms) backend offset, including startup padding (480 samples) and the existing FIR conversion. All three 1 s segments in both packet sizes agreed (normalized correlation >.9993). Native output was exactly identical between 10 and 20 ms packets on the 4.96 s clip. This is a signal delay, not the time to compute a frame. Do not count startup padding or FIR delay twice.

## Paced performance

Same recorded AF source as phase 4 (HAM 40m British radio 2021-11-28 7157.0kHz.wav by klankbeeld.mp3 from SSB Recordings.zip; ffmpeg mono 48 kHz f32le); exact 4.96 s prefix hash in JSON. Run benchmark_dpdf_latency.py with --seconds 5 --normal and uploaded checkpoint (VAD off). One run per setting. The original trained model and suppression settings remain unchanged.

| Configuration | p99 compute ms | Over interval | Late completion | Model + scheduling buffer ms |
|---|---:|---:|---:|---:|
| Contest 20 ms / 30 ms / 256 | 10.210 | 251/930 | 267/930 | 85.292 |
| Contest 10 ms / 16 ms / 256 | 6.197 | 13/930 | 21/930 | 71.292 |
| Contest 10 ms / 14 ms / 128 | 4.640 | 496/1860 | 518/1860 | 69.292 |
| Normal 20 ms / 50 ms / 512 | 12.423 | 11/465 | 17/465 | 105.292 |
| Normal 10 ms / 25 ms / 512 | 8.865 | 1/465 | 2/465 | 80.292 |

The 10 ms/256 and 10 ms/512 candidates are more reliable in these trials. 128 sample blocks not recommended from these results. Aligned complete output RMS error 1.81%, 1.81%, 0.97% respectively; error power in 2.7–3.4 kHz relative to reference band power 0.589%, 0.574%, 0.226%. These are differences, not absolute distortion metrics. No missing or late samples in worklet's sample-clock monitor, which is NOT proof of wall-clock reliability.

Repeat with CNN-GRU: first 12 s of same AF; use replay() from benchmark_dpdf_latency.py, one run per setting (128 omitted), fixed lag=2654, classic blanker/bandpass on, notch off, output={}, vad={"mode":"cnn_gru","model_path":<local v7 weights>}. Each completed 119 VAD packets with zero drops.

| Configuration | p99 compute ms | Over interval | Late completion |
|---|---:|---:|---:|
| Contest baseline | 14.979 | 603/2250 | 737/2250 |
| Contest candidate A | 5.648 | 41/2250 | 50/2250 |
| Normal baseline | 12.145 | 26/1125 | 27/1125 |
| Normal candidate A | 9.421 | 6/1125 | 8/1125 |

## Paired ASR pilot

Four distinct dev-clean utterances/speakers (IDs in paired CSV), first eligible 6–10 s utterance in sorted file order from first four sorted speaker IDs. 250–2950 Hz Butterworth band-limited speech and Gaussian noise; speech RMS .08, per-utterance matched SNR; 2 s noise-only startup and 0.5 s tail. Same mixtures across all configurations, exact checkpoint, fixed 2654-sample offset and configured buffer removed before ASR. RMS/output worklet enabled; VAD off to avoid nondeterministic asynchronous decisions in unpaced runs. ASR: uploaded wisper.zip faster-whisper model, CPU int8, 3 threads, beam 1, temperature 0, no ASR VAD, no previous-text conditioning, max_new_tokens 128. Word normalization and edit distance in benchmark_dpdf_wer_pilot.py. No claim these clips are unseen by previous model selection.

Run from app directory with the dev-clean archive, uploaded checkpoint, extracted whisper directory and a fresh output JSONL; for every speaker-index 0..3 and SNR -10,-5,0,5 run the script once. The JSONL captures hypotheses/references as well as error counts; paired counts retained in Git. Total 80 transcriptions, 87 reference words per SNR per configuration, 348 across SNR. Only four independent speaker clusters.

| SNR | Raw WER % | Contest 20 | Contest 10 | Normal 20 | Normal 10 |
|---|---:|---:|---:|---:|---:|
| -10 | 100.00 | 90.80 | 95.40 | 89.66 | 93.10 |
| -5 | 131.03 | 91.95 | 78.16 | 77.01 | 88.51 |
| 0 | 52.87 | 49.43 | 54.02 | 52.87 | 45.98 |
| +5 | 28.74 | 31.03 | 31.03 | 32.18 | 29.89 |
| Pooled | 78.16 | 65.80 | 64.66 | 62.93 | 64.37 |

WER can exceed 100% because of insertions. Pooled candidate minus baseline -1.15 pp contest, +1.44 pp normal. Descriptive paired speaker bootstrap (four clusters, 10000 resamples, seed 20261124) percentile intervals [-7.29,6.41] and [-3.30,5.21] pp; too few clusters for strong inference or equivalence. Screen only, not a final quality validation. No human listening or absolute high-band distortion test, no actual hardware test or sustained LAN workload.

## Decision

Intelligibility takes priority in both modes. Keep trained 16 kHz reference and existing defaults; do not switch to 8 kHz or claim compliance. Candidate 10 ms/16 ms/256 contest and 10 ms/25 ms/512 normal for expanded paired WER and actual Mac RF-to-audio latency tests, including CNN-GRU, representative real noise, and listening. Even 71.29 ms model+buffer exceeds 60 ms contest before hardware and network. The 55.29 ms backend offset alone leaves too little hardware margin. Optimize scheduling/transport before considering model architecture changes; any lower-lookahead model requires independent quality validation. Independent neural inference remains outstanding.
