# Fresh dev-clean DPDFNet-8 model-selection evaluation — 2026-11-09

**Outcome: the original step-1 WRR gain did not replicate on eight new speakers.** Under the prespecified trimmed WRR gate, the model is not selected. No additional optimizer update was completed under the proposed 2-second connected BPTT configuration.

## Frozen protocol

- Eight independently sampled speakers: **251, 422, 1272, 2428, 5338, 5895, 7976, 8842**, selected with seed 20261110 from LibriSpeech `dev-clean`, excluding previous WRR-selection voices and all eight named prior DPDF ceiling-study dev-clean speakers.
- Exactly 40 matched recordings, eight speakers at each of five input SNRs, **366 reference words per SNR**. For each SNR two noise examples per family (white, colored, solar, furnace); assigned to different speakers, not fully crossed within speakers.
- Offline Faster-Whisper base.en beam 2, VAD disabled; 4 s noise-only settling removed before ASR; SNR-based post-model caps 15/15/20/30/30 dB applied identically. WRR = (N−S−D)/N. Weighting 5/35/35/20/5% across −10/−5/0/+5/+10 dB.
- Trimmed primary metric excludes the single **lowest-WRR stock-model** clip in each SNR from **both** stock and step 1. It does not search for a favorable subset for the candidate. Full results are also retained. WER and insertions are diagnostic, not independent rejection criteria.

## Complete results

| Method | Full weighted WRR | Trimmed weighted WRR | Full weighted WER (diagnostic) |
|---|---:|---:|---:|
| Stock DPDFNet-8 | 43.13% | 46.35% | 72.87% |
| Long-context step 1 | 42.45% | 45.47% | 80.68% |

| Input SNR | Stock WRR | Step-1 WRR | Step 1 − stock |
|---:|---:|---:|---:|
| -10 dB | 4.10% | 6.01% | +1.91 pp |
| -5 dB | 18.03% | 14.48% | -3.55 pp |
| +0 dB | 48.09% | 49.45% | +1.37 pp |
| +5 dB | 77.87% | 77.60% | -0.27 pp |
| +10 dB | 84.15% | 84.97% | +0.82 pp |

**Primary trimmed ΔWRR:** -0.886 percentage points (step 1 minus stock). **Full untrimmed ΔWRR:** -0.683 points. Exploratory 95% speaker-cluster bootstrap interval for trimmed ΔWRR: **[-3.154, +1.337] pp** (8 speakers). Interval crosses zero.

### Frozen stock-only exclusions

| SNR | Excluded speaker | Lowest stock clip WRR |
|---:|---:|---:|
| -10 dB | 1272 | 0.00% |
| -5 dB | 7976 | 1.96% |
| +0 dB | 5338 | 17.39% |
| +5 dB | 1272 | 35.71% |
| +10 dB | 1272 | 71.43% |

### Noise-family descriptive differences (full data, NOT within-speaker causal effects)

| Noise family | Weighted ΔWRR (step 1 − stock) | Clips |
|---|---:|---:|
| white | -1.01 pp | 10 |
| colored | -0.71 pp | 10 |
| solar | -1.79 pp | 10 |
| furnace | +1.84 pp | 10 |

**Interpretation limitation:** noise-family assignment rotates across speakers and SNRs but is not a complete same-speaker/noise-family factorial. The real solar/furnace noise recordings were reused from the earlier validation-noise pool. Do not infer independent unseen-noise generalization or a causal noise-family effect from these cells.

## Conclusion and next training gate

The earlier single-cohort step-1 advantage (+0.61 pp trimmed WRR) is **not reproduced** on the new speakers (−0.89 pp). Given the wide bootstrap interval, this does **not** prove that stock is better; it does remove evidentiary support for choosing the trained model. Retain both immutable references and the independent test set. The strict WRR-only gate is **`do_not_advance_on_wrr`**.

A separate true **2-second connected-gradient** PyTorch training path is implemented and 38 tests pass, but the CPU attempted optimizer step failed under a 240-second timeout and then under a 4-GiB memory constraint. No new trained checkpoint or WRR inference result may be claimed. A higher-memory/GPU run and parity-verified ONNX export are required before further comparisons.

## Source assets and provenance

- Frozen source and output file hashes: `eval/fresh_dev_clean_40/evaluation_manifest.json`; all 40 WAV SHA256 values independently verified.
- Models: `models/stock8.onnx`, `runs/long8_monitor_20261109/step0001.onnx`; both unchanged.
- Full per-clip transcripts, N/S/D/I, WRR, WER: `runs/fresh_v2_stock/observations/*.json`, `runs/fresh_v2_step1/observations/*.json`. Paired machine-readable analysis: `reports/fresh_v2_step1_vs_stock.json`.
- Official model architecture: https://github.com/ceva-ip/DPDFNet ; corpus: https://www.openslr.org/12 .