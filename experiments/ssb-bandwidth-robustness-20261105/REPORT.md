> **Update 5 November 2026:** The DPDFNet-2/Faster-Whisper WER evaluation has now been executed, including a frozen 2.7 kHz development selection and independent-speaker validation across four SSB bandwidths. See [WER_FINAL_REPORT_20261105.md](WER_FINAL_REPORT_20261105.md) and the accompanying WER CSV files. The material below documents the preceding acoustic-only stage, not the latest conclusions.

# SSB Speech Lab — 2.7 kHz optimization and bandwidth robustness

**Experiment date:** 5 November 2026.  **Status:** input generation and conventional-filter acoustic screening completed; DPDFNet-2/ASR WER evaluation prepared but **not executed in this runtime**. This is not a production-preset selection.

## Question and success criteria

Compare the complete WER trade-off for unfiltered mixture, conventional filter (CF) alone, direct DPDFNet-2, and CF→DPDFNet-2. Optimize CF **jointly** with the neural suppressor, including the 0/0/0 bypass. At SNR ≤ 0 dB, minimize pooled ASR WER first and use noise attenuation to break ties. At positive SNR, reduce background noise subject to preserving recognition; the proposed development-selection rule permits at most **+2 WER percentage points** relative to the unfiltered mixture (a provisional engineering criterion, not one established by listening). Compare bandwidth robustness without retuning to the evaluation data. RNNoise and solar/furnace interference are excluded.

## What was executed

* Reconstructed six LibriSpeech `dev-clean` target utterances and 10-second same-speaker warm-ups. Original development speakers: 174 and 2078. Speaker-disjoint check voices: 84, 251, 1462, 6319. The latter four were used in earlier experiments, so they are **not a fresh, project-wide blind holdout**.
* Generated exact-SNR, **one-speaker + synthetic Gaussian hiss** mixtures. Noise has no other voices or real-radio recordings.
* Four effective passbands using a fourth-order **forward-backward Butterworth** bandpass at 16 kHz: 2.1 kHz = 250–2350 Hz; 2.4 kHz = 250–2650 Hz; 2.7 kHz = 250–2950 Hz; 3.0 kHz = 250–3250 Hz. This is a *controlled approximation*, **not** a bit-for-bit reproduction of the browser AudioWorklet's causal soft/sharp bandpasses. The speech and noise were filtered once *before* mixing; no post-mixture bandpass was applied.
* Eight input SNR levels: −10, −7.5, −5, −2.5, 0, +2.5, +5 and +10 dB, computed over the scored utterance. Two seconds noise-only followed by ten seconds same-speaker speech for filter adaptation; the scored target starts at 12 seconds. Full transcriptions apply to the entire scored utterance—no clipped target references.
* **192 matched speaker/bandwidth/SNR conditions; 576 lossless FLAC inputs**, including noise-only and clean references. The package's integrity checker verified all 192 cases: the measured SNR is within 0.05 dB, mixture ≈ clean + noise within 16-bit quantization error, no clipping, correct reference/speaker correspondence.
* **720 individual measured CF acoustic comparisons**: 112 full-grid observations on the two 2.7 kHz development voices, plus 608 checks on four other speakers across all four bandwidths. Seven component/integrity tests passed.

## Measured acoustic screening — four speaker-disjoint check voices, 2.7 kHz

Here W/M/S denotes Wiener / mask / spectral suppression percentage. **SI-SDR is NOT WER, and noise-only attenuation is NOT speech intelligibility**. Values are means over four narrators; SI-SDR is computed on scored speech relative to the known clean band-limited signal. Noise-only attenuation is the output RMS decrease over the 0.75–1.9 s noise-only segment versus the same raw mixture.

| SNR | CF W/M/S | Mean SI-SDR (dB) | Noise-only attenuation (dB) |
|---:|---|---:|---:|
| 0 | 0/0/0 (unfiltered) | 0.01 | 0.00 |
| 0 | 0/5/35 | 3.11 | 2.84 |
| 0 | 0/10/45 | 4.57 | 4.12 |
| 0 | 2/10/50 | 5.05 | 4.79 |
| 0 | 5/15/25 | 2.08 | 2.13 |
| 0 | 5/15/55 | 5.40 | 5.54 |
| 0 | 5/30/65 | 5.66 | 6.57 |
| +10 | 0/0/0 (unfiltered) | 10.00 | 0.00 |
| +10 | 0/5/35 | 11.54 | 2.84 |
| +10 | 0/10/45 | 11.36 | 4.12 |
| +10 | 5/15/25 | 11.48 | 2.30 |
| +10 | 5/30/65 | 9.99 | 6.89 |

**Interpretation:** stronger CF generally attenuates more hiss, but at +10 dB the 5/30/65 setting does **not** improve SI-SDR relative to doing nothing; this raises a speech-distortion concern. At 0 dB it has higher SI-SDR and more quiet noise attenuation than the low-mask settings. This does not demonstrate that its subjective "underwater" artifact or WER is better or worse. The 0/10/45 choice remains a useful test candidate, **not a winner**.

## Bandwidth robustness — W0/M5/S35

Averaging over the same four check voices at 0 dB input SNR:

| Bandwidth | Mean SI-SDR, no CF | Mean SI-SDR, CF 0/5/35 | Noise-only attenuation |
|---:|---:|---:|---:|
| 2.1 kHz | 0.02 dB | 2.94 dB | 2.86 dB |
| 2.4 kHz | 0.01 dB | 3.03 dB | 2.85 dB |
| 2.7 kHz | 0.01 dB | 3.11 dB | 2.84 dB |
| 3.0 kHz | 0.01 dB | 3.17 dB | 2.83 dB |

The CF acoustic measurements vary gradually over these bandwidths. This does **not** establish that WER is insensitive to bandwidth or that a bandwidth-specific preset is unnecessary: those are the hypotheses for the neural+ASR evaluation.

## DPDF/ASR execution limitation

The attached DPDF model and Faster-Whisper offline wheels target **CPython 3.12**, whereas the available execution environment is **CPython 3.13**. The native `onnxruntime`/`ctranslate2` wheels cannot be loaded here. Offline package installation cannot retrieve alternate compatible native packages. Therefore **no new DPDF inference, WER, or CF→DPDF optimization result has been measured for this four-bandwidth experiment**, and we must not reuse WER from different input mixtures as though matched.

The bundled `run_dpdf_asr.py` runs real DPDFNet-2 at its explicitly named **8-kHz** rate (16 kHz input resampled once), aligns model latency, compares unfiltered/CF-only/direct-DPDF/hybrid, scores Faster-Whisper WER, saves full hypotheses, and supports experimental no-cap/20 dB/25 dB post-model magnitude floors. `freeze_wer.py` implements development-only SNR-specific selection followed by a separate validation pass on **all four bandwidths**. Model-internal alpha / attenuation sliders are not tuned in this implementation; post-model floors are not equivalent to native model knobs.

The dry-run test schedules **448 development ASR rows at 2.7 kHz** across 16 speaker/SNR mixtures. Validation requires a pre-existing frozen development lookup and refuses to proceed without it. This guard was tested.

## Commands (compatible 3.12 Linux environment)

Use the user's `SSB_Py312_Linux_Wheels_fixed.zip` bundle, offline Faster-Whisper `wisper.zip`, and `dpdfnet2_8khz(1).onnx`. Python 3.12 must be installed separately. Unpack the model ZIP into a directory containing `model.bin`, `config.json`, `tokenizer.json`, etc. Install from the wheelhouse without remote downloads. Then run:

```sh
python3.12 run_dpdf_asr.py --dataset dataset --phase development \
  --output development_wer.csv --dpdf-model 'dpdfnet2_8khz(1).onnx' \
  --whisper-dir whisper
python3.12 freeze_wer.py --development-csv development_wer.csv \
  --out frozen_presets.json
python3.12 run_dpdf_asr.py --dataset dataset --phase validation \
  --output validation_wer.csv --frozen frozen_presets.json \
  --dpdf-model 'dpdfnet2_8khz(1).onnx' --whisper-dir whisper
```

Here `dataset` contains FLAC files and `manifest.json` from the full data ZIP. The pinned older model and python wheel files are **not** distributed in this output ZIP; they are already included among the project's uploaded assets. Scripts do not require internet when their prerequisites are installed.

## Decision

**Do not change the live SSB Speech Lab presets.** Input validation, CF acoustic characterization, and bandwidth robustness of acoustics are complete. WER-driven joint selection and confirmation remain unexecuted in this runtime. In particular no claim is made that CF 0/10/45 or CF 5/30/65 is best for intelligibility. Further genuine-radio validation should use verified speech-free receiver noise, rather than prior voice-contaminated QSO clips.

**Data provenance:** LibriSpeech, Panayotov et al. (2015), *LibriSpeech: An ASR corpus based on public domain audio books*, ICASSP; LibriSpeech audio corpus © 2014 Vassil Panayotov, CC BY 4.0. Corpus licensing: https://creativecommons.org/licenses/by/4.0/ . Original source metadata and `*.trans.txt` accompany the upstream corpus. Earlier project [SSB Lab experiments](https://github.com/mbiehl66/SSB-Lab/tree/main/experiments) were used to identify promising CF strengths; no old WER was transplanted to new mixtures.