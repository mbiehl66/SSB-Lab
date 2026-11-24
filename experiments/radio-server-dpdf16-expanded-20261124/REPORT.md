# Expanded trained DPDFNet-8 latency-quality screen

2026-11-24. All 48 planned matched conditions completed; 240 ASR transcriptions, eight distinct test-clean utterances/speakers, 684 reference words per configuration. Uncompensated 10 ms candidates compared with original 20 ms settings. Test code: benchmark_dpdf_wer_expanded.py, commit 240b3c5f03434bb3bb8625efa564be8962e8883e. Exact trained checkpoint Git blob e0ca594ecd3b9ff7908e0359da5a1ec3eb484bfa, SHA256 cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37. ASR model.bin SHA256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef. 250–2950 Hz bandlimited speech/noise; 2 s noise startup, 0.5 s tail; Gaussian and recorded Furnace Noise 1.mp4 / Solar noise 1a.mp4 converted to 48 kHz mono float32. Noise files SHA256 furnace1.f32 8da7f5dce4298dba8ccfcdb1637eb6f9a9c986c9bb90cbb2f82dcbffb6ea518b; solar1.f32 bee4a0366c8393b8bb45dd1beb52bcbc1eea748e74f25f2d0d905ba7067e0b06. No VAD or automatic trackers; output RMS/LUFS enabled. Fixed calibrated lag 2654 samples. Identical noise mixtures per matched condition. CPU int8 Whisper, beam 1, temperature 0, no VAD or previous text conditioning. Four worker processes, one ASR thread each. Not a real-time throughput test.

| Noise | SNR | Raw | Contest 20 | Contest 10 | Normal 20 | Normal 10 |
|---|---:|---:|---:|---:|---:|---:|
| Gaussian | -10 | 97.37 | 97.37 | 97.37 | 98.25 | 93.86 |
| Gaussian | 0 | 45.61 | 42.11 | 42.11 | 42.98 | 42.98 |
| Furnace | -10 | 117.54 | 64.91 | 65.79 | 68.42 | 63.16 |
| Furnace | 0 | 13.16 | 21.05 | 21.05 | 19.30 | 21.05 |
| Solar | -10 | 85.09 | 74.56 | 70.18 | 67.54 | 76.32 |
| Solar | 0 | 10.53 | 17.54 | 21.05 | 19.30 | 24.56 |
| Pooled WER % | | 61.55 | 52.92 | 52.92 | 52.63 | 53.65 |

Paired speaker bootstrap, 20,000 resamples, seed 20261124, eight clusters: contest candidate minus baseline 0 pp, percentile 95% interval [-2.028985507, 1.934523810]; normal +1.023391813 pp, [-1.132686084, 2.966101695]. No equivalence margin specified, no equivalence conclusion. One furnace raw cell had 59 errors on 14 words; insertions can make WER exceed 100%. These are eight utterances repeated across conditions, not 48 independent utterances. Only one recording per interference type; no real-radio transcription ground truth.

## Experimental startup-state compensation

Commit 3ea21c279069f6feedfb8ff1646df176966dcb08 introduces opt-in reference_buffer_ms; exact waveform equality on tested signals after aligning latency, with fixed lag, default band edges, VAD/trackers off. On recorded AF, contest aligned 239200 samples (uncompensated relative RMS error .018227702, compensated 0); normal 238416 samples (.009766223, compensated 0). On utterance 1284-1180-0003 at -10 dB, Gaussian, furnace and solar each gave exact equality across 351584 contest and 351056 normal aligned samples. Noise seed 8, recorded noise prefix, same filter/RMS/SNR as screen. 40 regression tests passed in 36.592 s including reset. No waveform-equivalence claim outside tested configurations. The 240 ASR results predate compensation; not a compensated-profile ASR evaluation. Runtime defaults unchanged. Next: verify VAD with sample-time-aligned decisions, then sustained hardware trials. Intelligibility takes precedence over meeting 60 ms; model+buffer remains 71.29/80.29 ms before hardware/network for candidates.
