# SSB RNNoise-topology 20-second continuous-state experiment — 8 Nov 2026

**Status: completed exploratory training and beam-2 WER evaluation. Not native Xiph RNNoise, not deployed.** The earlier 2-second-reset experiment is **retracted**. Do not use its results to draw conclusions about longer recurrent settling or QSB.

## Corrected protocol

- Architecture: compact 95,841-parameter two-convolution, three-GRU RNNoise **topology** with **custom non-native 8 kHz, 65-dimensional spectral features** and 32-band gain head. This is **not the native 48 kHz Xiph RNNoise feature representation or checkpoint**, and the learned PyTorch weights cannot directly replace stock RNNoise.
- Training: full **20.03-second continuous examples** (2,004 input frames, 2,000 outputs). GRU hidden states persist through the entire example. Truncated backpropagation spans **5 seconds** per chunk with state detached, **not reset**, between chunks, and one optimizer step per full example batch. Inference is uninterrupted across the entire test recording.
- Data: 500 original clean Opus utterances from **32 training speakers** (~110.4 minutes distinct speech); 110 validation utterances from **8 disjoint validation speakers** (~23.2 minutes). Bandlimited Gaussian receiver noise with nominal SNR −15…+6 dB; 20-second random mixtures.
- Three variants initialized identically: **small20** = 200 training examples × 6 epochs (150 parameter updates); **nofade** = 800 examples × 6 epochs (600 updates); **qsb** = 800 examples × 6 epochs (600 updates). The small/large comparison therefore tests additional **data exposure plus optimizer updates**, not independent data volume alone.
- QSB affected **278/800 (34.8%)** of training examples, as smooth speech-only fading (normally 3–14 dB, occasionally 14–20 dB); the independent Gaussian noise never fades with the desired speech. The QSB/no-QSB feature sets use matching speech and noise.
- Best validation loss: **small20 0.35149 (epoch 6); nofade 0.31273 (epoch 6); qsb 0.31575 (epoch 6)**. Model selection was based on validation loss, *not* test WER.

## Test and trim rule

- Six **previously unused, speaker-disjoint test-clean speakers**: 4446, 4507, 4970, 4992, 5105, 5142; complete utterances assembled into ≥20 s per speaker. **Four seconds of noise-only lead** precedes speech, allowing models to settle; speech-only audio is submitted to ASR after all models have processed the lead.
- Identical target speech/noise realization for each model, nominal SNR of **−10, −5 or 0 dB**, QSB on/off. **401 reference words** across six independent speaker passages per acoustic cell.
- Faster-Whisper **base.en, beam size 2**, int8 CPU, no VAD, temperature 0, no prompt carryover, and explicit 8→16 kHz resampling. Scores retain full hypotheses and substitutions (S), deletions (D), insertions (I).
- For each processor × SNR × fading cell, drop the **one highest individual WER** among six samples and pool the remaining five. Because the excluded speaker may differ by processor, the six-sample results and common-speaker removal (using raw-audio's worst sample) are also reported.
- DPDF comparator uses supplied **dpdfnet2_8khz(1).onnx** default streaming enhancer, **not independently confirmed as continuity model 05**. No output-level matching or ALC.

## Processor-specific highest-WER sample excluded: WER (%), lower is better

| SNR | QSB | Raw | Small 20 s | Expanded 20 s | Expanded + QSB | DPDFNet-2 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 dB | No | 100.31 | 107.23 | 118.53 | 125.55 | **93.07** |
| −10 dB | Yes | 98.11 | 114.47 | 117.31 | **96.70** | 103.30 |
| −5 dB | No | 134.04 | 100.82 | 91.82 | 93.13 | **81.32** |
| −5 dB | Yes | 91.76 | 95.60 | 94.65 | 108.26 | **87.35** |
| 0 dB | No | 69.81 | 74.84 | 74.18 | 76.10 | **54.40** |
| 0 dB | Yes | 76.73 | 75.79 | 79.67 | 118.96 | **65.38** |

## All six samples: WER (%) without exclusion

| SNR | QSB | Raw | Small 20 s | Expanded 20 s | Expanded + QSB | DPDFNet-2 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 dB | No | 128.68 | 113.72 | 133.17 | 148.13 | **110.72** |
| −10 dB | Yes | **98.50** | 145.14 | 124.19 | 128.68 | 109.73 |
| −5 dB | No | 154.36 | 138.15 | 145.14 | 113.47 | **85.79** |
| −5 dB | Yes | 137.91 | 122.69 | 118.20 | 122.44 | **96.51** |
| 0 dB | No | 98.75 | 81.80 | 99.25 | 110.97 | **57.36** |
| 0 dB | Yes | 114.96 | 81.05 | 81.05 | 135.16 | **69.33** |

## Strictly paired common removal: exclude the same raw-worst speaker for all models

| SNR | QSB | Raw | Small 20 s | Expanded 20 s | Expanded + QSB | DPDFNet-2 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 dB | No | **100.31** | 107.23 | 138.36 | 161.95 | 116.04 |
| −10 dB | Yes | **98.11** | 114.47 | 132.08 | 137.74 | 114.78 |
| −5 dB | No | 134.04 | 143.07 | 157.83 | 119.58 | **88.25** |
| −5 dB | Yes | **91.76** | 124.73 | 117.31 | 123.90 | 96.15 |
| 0 dB | No | 69.81 | 74.84 | 100.94 | 116.98 | **56.60** |
| 0 dB | Yes | 76.73 | 75.79 | 77.99 | 100.94 | **64.47** |

## Inference and limitations

- More training exposure improved **feature-validation loss**, but **did not consistently improve held-out WER**. The apparent −5 dB/no-QSB gain of the expanded model (91.82 vs 100.82) under processor-specific trimming disappears with strict pairing (157.83 vs 143.07).
- **QSB training did not establish a reliable intelligibility gain.** Its apparent −10 dB/fading win on processor-specific trimming is reversed in strictly paired/common-removal and untrimmed analyses.
- **DPDFNet had the lowest WER of the tested enhancement models in all six conditions with the full, untrimmed six-sample data.** With strictly paired common removal, it had the lowest enhanced-audio WER in **four of six** cells (all −5 and 0 dB cells). The small 20-second model scored lower at −10 dB without fading (107.23% vs DPDF 116.04%) and with fading (114.47% vs DPDF 114.78%). Those −10 dB WERs are near or above 100%, so this is not evidence of reliable intelligibility superiority. Retain DPDF as the leading model overall, without claiming it universally improves every recording.
- Large Whisper insertion/repetition bursts can produce WER >100%; these are ASR artifacts, not direct subjective listening intelligibility. With only six independent test-speaker clusters and one Gaussian-noise seed per speaker, intervals are unstable; results remain **exploratory**, not production-certifying.
- **Not a full-scale test of native RNNoise.** Xiph upstream recommends at least 10,000 20-second feature sequences and ~75,000 optimization updates; the largest experimental run used 800 and 600. No labeled real received radio speech, full live-app evaluation, listening-panel scores, or latency measurement. No deployed application settings have changed.

## Reproducibility

All three trained PyTorch checkpoints, exact full per-clip hypotheses, S/D/I decompositions, seeds/speaker manifests, test/production code, training histories, checksums and paired listening WAVs were delivered as downloadable conversation artifacts. Large source corpora, speech recordings and pretrained models are **not** checked into this repository. These checkpoints are **not directly deployable as native RNNoise**.

Source and training protocol: https://github.com/xiph/rnnoise . Valin (2018): https://arxiv.org/abs/1709.08243 .
