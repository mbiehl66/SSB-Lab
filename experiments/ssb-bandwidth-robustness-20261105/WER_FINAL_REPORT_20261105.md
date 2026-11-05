# SSB Speech Lab — DPDFNet-2 and conventional filtering: actual ASR results

**Executed:** 5 November 2026. **Status:** development and independent-speaker validation completed for 2.7 kHz; cross-bandwidth validation completed at −5, 0 and +5 dB. **Not** a validated live-radio preset.

## Experiment validity and processing

- The source is LibriSpeech dev-clean, precisely one known voice mixed with seeded Gaussian receiver-like hiss band-limited to the same passband. This benchmark contains no second voice or recorded HF/QSO interference. It is a *synthetic control* rather than a test with real receiver noise.
- Bandwidths: 2.1 kHz (250–2350 Hz), 2.4 kHz (250–2650 Hz), 2.7 kHz (250–2950 Hz), and 3.0 kHz (250–3250 Hz). Clean speech and noise were each filtered **once before mixing**. No additional receiver front-end or impulse blanker was applied.
- Evaluation speech starts at 12 seconds, after 2 seconds of noise-only material and 10 seconds of speech/noise warm-up. Mixture SNR is verified for the scored passage.
- ASR: offline Faster-Whisper `base.en`, `beam_size=1`, deterministic decoding and the original reference transcripts. Word-level WER includes insertions and can exceed 100%.
- Neural: actual supplied DPDFNet-2 model `dpdfnet2_8khz(1).onnx` run at 8 kHz through `dpdfnet.StreamEnhancer(model='dpdfnet2_8khz')`; input/output converted from/to 16 kHz. Measured output alignment delay: 640 samples at 16 kHz = 40 ms. Post-model spectral magnitude floors of 20 and 25 dB were **experimental**, not native model suppression parameters; there was no dry/wet mix.
- Conventional filters applied in order multiframe Wiener → time-frequency mask → spectral suppressor; W/M/S percentage profiles: **0/0/0**, 0/5/35, 0/10/45, 5/15/25, and 5/30/65. The neural ceilings and CF profiles were varied **jointly** (not preselected using conventional-only WER). Strong CF was retained as an explicit comparator.
- Development: two distinct speakers 174 and 2078, 86 total reference words per SNR, **320** observations at 2.7 kHz. Select per-SNR configurations on this set **only**. At SNR ≤ 0 minimize pooled WER (tie-break quiet-region noise attenuation). At positive SNR constrain WER degradation to ≤2 percentage points over unfiltered development WER, then maximize quiet-region attenuation. This rule is an experimental convention, not a validated clinical/statistical threshold.
- Validation: four entirely separate speakers 84, 251, 1462, 6319; 183 reference words per SNR. Frozen configurations selected above were compared with fixed direct-DPDF 20 dB and 25 dB caps, and the unfiltered baseline, without modifying settings after inspecting validation results. **124** inference/ASR observations at 2.7 kHz. Additional **144** observations at 2.1, 2.4, 3.0 kHz and SNR −5, 0, +5 dB. Thus **588** new WER observations, including 320 development and 268 validation.

## Main: 2.7 kHz, independent validation (WER %, lower is better)

Each row is based on 183 official reference words pooled over four speakers. The frozen CF/DPDF selection is *one* configuration per SNR picked using only the development set; direct-DPDF caps are fixed comparison arms.

| Input SNR | Unfiltered | Direct DPDF cap 20 | Direct DPDF cap 25 | Frozen CF/DPDF | Frozen W/M/S and DPDF cap |
|---:|---:|---:|---:|---:|---|
| −10 | 100.00 | **89.62** | 97.81 | 98.36 | 0/10/45, cap25 |
| −7.5 | 100.55 | **91.80** | 93.44 | 93.99 | 0/10/45, cap20 |
| −5 | 101.64 | 86.34 | 91.80 | **84.70** | 5/15/25, cap25 |
| −2.5 | 94.54 | **64.48** | 68.31 | **64.48** | 0/0/0, cap20 |
| 0 | 72.68 | **56.28** | **56.28** | 61.75 | 5/15/25, cap20 |
| +2.5 | 65.03 | **43.17** | 47.54 | 61.20 | 5/15/25, unrestricted |
| +5 | 42.08 | 35.52 | 36.07 | **34.97** | 5/15/25, cap25 |
| +10 | 25.68 | **17.49** | **17.49** | 38.80 | 5/30/65, unrestricted |

The small hybrid advantage at −5 dB is **3 fewer errors in 183 words** than direct DPDF cap20; the +5 dB difference is **1 fewer error**. Both are too small for a general superiority claim. At +10, the frozen stronger mask/spectral combination caused **39 more errors** than direct DPDF, demonstrating severe development-set overfit.

DPDF direct cap20 increased average SI-SDR (clean-reference signal-to-distortion ratio) from approximately 0.01 dB unfiltered to 11.10 dB at 0 dB input SNR, and reduced initial noise-only RMS by ~20.1 dB. Cap25 increased mean SI-SDR to ~11.36 dB and noise-only attenuation to ~25.1 dB. **Noise-only attenuation is not the same thing as speech-present output SNR or listener-rated comfort.** DPDF's cap enforces an attenuation floor in the post-model spectrum, so attenuation values around the cap are not independent evidence of perceptual improvement.

## Bandwidth robustness: independent validation (WER %, lower is better)

These SNR anchors were tested **without changing the settings frozen at 2.7 kHz**. Each row uses 183 reference words.

| Bandwidth | Input SNR | Unfiltered | Direct DPDF cap20 | Direct DPDF cap25 | Frozen CF/DPDF |
|---|---:|---:|---:|---:|---:|
| 2.1 kHz | −5 | 95.63 | 93.44 | 91.26 | **86.89** |
| 2.1 kHz | 0 | 91.26 | **61.75** | 63.93 | 63.93 |
| 2.1 kHz | +5 | 45.36 | **41.53** | 43.17 | 43.72 |
| 2.4 kHz | −5 | 102.19 | **84.15** | 91.26 | 89.07 |
| 2.4 kHz | 0 | 74.32 | 61.20 | **59.56** | 63.39 |
| 2.4 kHz | +5 | 46.99 | 41.53 | 38.25 | **36.61** |
| 3.0 kHz | −5 | 110.38 | **79.78** | 87.43 | 83.61 |
| 3.0 kHz | 0 | 72.13 | 58.47 | 57.38 | **51.91** |
| 3.0 kHz | +5 | 40.98 | **33.33** | 34.43 | 33.88 |

The hybrid advantage is **not smooth or universal across bandwidth**. At 2.1 kHz and −5 dB, a frozen hybrid happens to perform better; at 2.4 and 3.0 kHz, direct DPDF cap20 performs better. These are paired observations from just four validation voices; do not infer robust bandwidth-specific presets.

## Interpretation and next experimental gate

1. **Direct DPDFNet-2 with CF 0/0/0 is the preferred experimental baseline.** It consistently improves pooled WER over the unfiltered mixture on the independent 2.7 kHz voices at all evaluated SNRs; the hybrid's occasional small gains are not stable enough to justify automatic CF ahead of DPDF.
2. The speculation that mask 30% introduces speech-damaging watery artifacts remains **plausible but unproven by the present WER data alone**. The 5/30/65 chain selected on two development speakers at +10 dB badly underperformed on four new voices. This demonstrates that the strong chain is risky, but does not isolate the mask from the Wiener and spectral settings or measure the artifact perceptually.
3. Increasing spectral suppression with mask ≤15% may improve noise comfort, but matched listening and additional voices are needed to optimize the **noise reduction conditional on preserved WER**. At +5 dB the frozen CF/DPDF difference is one error in 183 words.
4. The development-set optimization with 86 words and many settings clearly overfits. Do not treat the frozen per-SNR grid as production settings, interpolate its discontinuous values, or use validation data to reselect without a further independent test split.
5. This evaluation uses Gaussian hiss, not real HF background noise; no impulse bursts, solar comb, co-channel speech, fades, or adjacent-station interference were modeled. Results apply to the controlled single-speaker experiment only. The model is not retrained, and no live application's defaults were modified.
6. Next stage: substantially more speaker-disjoint LibriSpeech data and independent seeded noise realizations, plus *verified speech-free real HF receiver noise*. Freeze a simple direct-DPDF20 baseline and a small low-mask/higher-spectral hybrid family for confirmatory testing. Test direct DPDF25 for potential high-SNR noise-comfort advantages subject to a prespecified WER noninferiority margin and listener checks.

## Reproduce the result

All source code and model-independent input files are included in the bandwidth project archive. Place the supplied 8 kHz DPDF ONNX file and local Faster-Whisper model separately. The complete 320+124+144 matched observations, exact decoded transcripts, frozen selections and derived summaries accompany this report.

Run with Python 3.13 (this run), `dpdfnet 0.6.0`, `faster-whisper 1.2.1`, `onnxruntime 1.31.1`, and original repo's `broadband_chain.py`. The Python 3.13 WER wheels and generic dpdfnet Python package worked offline. See `run_compact.py`, `run_dpdf_asr.py`, and `freeze_wer.py`. No external model downloads were used.

The dataset's 576 binary FLAC controls are omitted from GitHub by the existing repository `.gitignore`; they are provided in the earlier six speaker-specific archives / benchmark bundle. The result CSVs and inference source code are committed separately.