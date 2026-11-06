# SSB Speech Lab — DPDFNet-2 suppression ceiling versus WER and background hiss

**Completed:** 6 November 2026. **Status:** completed exploratory, speaker-disjoint holdout. **No live-app presets updated.** Scope is ordinary Gaussian receiver-like noise, not furnace, solar, CW, or competing speech. The model weights were **not trained** or changed.

## Objective and protocol

Optimize DPDFNet-2 inference suppression for speech recognition and listening comfort. For SNR ≤ 0 dB, primary endpoint is pooled transcript WER; secondary endpoint is mean noise attenuation. For higher SNR, improve noise attenuation without unacceptable WER deterioration. Separately test whether light conventional filtering (CF) improves the output of DPDFNet-2.

Eight **new** LibriSpeech `dev-clean` speakers were divided *before testing* into four development voices (2412, 2803, 3000, 3081) and four confirmation voices (3170, 3536, 3752, 3853). These are separate from the earlier 12-speaker confirmation cohort. One target narrator plus speech-free synthetic Gaussian hiss, once filtered into the 250–2950 Hz SSB passband, with no extra receiver front-end. Initial two seconds noise-only, then ten seconds of same-speaker warm-up; score only the subsequent 7–15-second utterance. Exact SNR in the scored interval: −5, 0 and +5 dB. Development: white Gaussian noise; independent confirmation: white and colored Gaussian noise (amplitude ~f^-0.35), distinct per-speaker deterministic seeds.

Offline Faster-Whisper `base.en` transcribes the 16-kHz output of the genuine 8-kHz DPDFNet-2 ONNX model. DPDF delay is measured and corrected (approximately 40 ms at 16 kHz). The 15/20/25/30/35 dB settings are **experimental STFT post-model magnitude floors**, *not* native DPDF model controls; no wet/dry blend or extra attack/release smoothing. Reference transcripts are official LibriSpeech texts. WER above 100% is valid when insertion errors occur. Quiet-region attenuation is measured as the difference in RMS dB during 0.5–2.0 seconds, not an in-speech SNR improvement or a formal listener score. SI-SDR is preserved in CSVs, not substituted for WER.

Checkpoint method: each completed ASR observation is written to an individual fsync'd JSON file and atomically renamed. The first pass was stopped when a shared CSV was repeatedly replaced mid-write. Its valid snapshots were recovered and all missing cases rerun; every observation was subsequently verified by independently recomputing the Levenshtein word errors. Exactly **192** development and **208** confirmation observations are complete, with no duplicate condition keys. Clean bandlimited speech yielded **5 errors across 248 words (2.02% WER)** over all eight speakers.

## Development results — direct DPDF only (4 speakers, 124 words/SNR)

| SNR | Raw WER | Cap 15 | Cap 20 | Cap 25 | Cap 30 | Cap 35 |
|---:|---:|---:|---:|---:|---:|---:|
| −5 dB | 95.97% | 87.10% | **81.45%** | 90.32% | 83.87% | **81.45%** |
| 0 dB | 73.39% | 65.32% | **59.68%** | 61.29% | **59.68%** | 64.52% |
| +5 dB | 40.32% | 34.68% | 36.29% | 33.06% | **30.65%** | 41.13% |

Joint CF choices were selected on *development only* and frozen in `frozen.json` before the independent test: −5 dB **CF 0/5/35→DPDF cap25** (78.23% WER); 0 dB **CF 5/15/25→DPDF cap20** (52.42% WER); +5 dB **direct DPDF cap30** (30.65% WER). These are development hypotheses, not validated presets.

## Independent confirmation — direct DPDF (4 unseen speakers × 2 noise families, 248 word instances/SNR)

| SNR | Unfiltered WER | DPDF cap15 | cap20 | cap25 | cap30 | cap35 |
|---:|---:|---:|---:|---:|---:|---:|
| −5 dB | 101.61% | **75.00%** | 79.44% | 84.27% | 85.08% | 84.68% |
| 0 dB | 68.15% | 50.81% | **48.39%** | 51.61% | 49.60% | 51.61% |
| +5 dB | 31.05% | 24.19% | 21.37% | 22.58% | **20.97%** | 22.58% |

### Measured mean quiet-region attenuation (dB relative to unfiltered input)

| SNR | cap15 | cap20 | cap25 | cap30 | cap35 |
|---:|---:|---:|---:|---:|---:|
| −5 dB | 15.2 | 19.9 | 24.1 | 27.9 | 31.5 |
| 0 dB | 15.2 | 20.1 | 24.7 | 28.7 | 32.3 |
| +5 dB | 15.2 | 20.2 | 25.0 | 29.4 | 33.3 |

These attenuation differences should not be interpreted as *speech-present SNR gains*. Per-input, per-speaker SI-SDR values are available in `validation_complete.csv`.

### Speaker-cluster paired differences

Compare alternative versus direct DPDF cap20 (positive = **worse** WER). The exploratory 95% intervals resample **four speakers** with both noise realizations kept together. They are highly unstable with so few independent voices and are not evidence of practical equivalence.

| SNR | Alternative | Δ WER (percentage points) | Speaker-bootstrap 95% interval |
|---:|---|---:|---|
| −5 | Direct cap15 | −4.44 | [−8.92, +0.84] |
| 0 | Direct cap30 | +1.21 | [−1.59, +4.10] |
| +5 | Direct cap30 | −0.40 | [−1.70, +0.78] |
| 0 | Direct cap35 | +3.23 | [+0.80, +5.69] |

The cap30 versus cap20 contrast **changes direction across noise spectra**: at 0 dB, cap30 is worse with white noise (56.45 versus 48.39% WER) but better with colored noise (42.74 versus 48.39%). At +5 dB, cap30 improves white-noise WER (25.81 versus 30.65%) but worsens colored-noise WER (16.13 versus 12.10%). Hence cap30 cannot be declared reliably superior by pooled WER alone.

### Conventional filters: frozen validation

| SNR | Frozen development chain | Confirmatory WER | Direct cap20 WER | Difference |
|---:|---|---:|---:|---:|
| −5 | CF 0/5/35 → DPDF cap25 | 87.10% | 79.44% | +7.66 pp |
| 0 | CF 5/15/25 → DPDF cap20 | 49.60% | 48.39% | +1.21 pp |
| +5 | CF bypass → DPDF cap30 | 20.97% | 21.37% | −0.40 pp |

The two development-selected CF advantages **failed to generalize**. Additional fixed CF 0/5/35→DPDF cap20 generated 89.11%, 53.23% and 29.84% WER at −5, 0 and +5 dB respectively, compared with direct cap20 WER of 79.44%, 48.39% and 21.37%. The large 5/30/65 CF configuration was evaluated in the development set only; existing independent prior experiments already demonstrate it can damage intelligibility. This experiment does **not** isolate the independent causal effect of mask30 versus other CF components on audible underwater artifacts.

## Provisional operating guidance (research candidates, NOT production presets)

- **Keep Wiener/mask/spectral at 0/0/0 by default before DPDF.** CF is optional for perceived listening comfort; it has no reproduced WER advantage in the tested conditions.
- **At −5 dB:** cap15 deserves a listening comparison with cap20. Cap15 achieved 75.00% versus 79.44% WER but reduced hiss by ~4.7 dB less. The interval for WER improvement includes zero, and WER remains high for both.
- **At 0 dB:** cap20 is the conservative WER-first candidate. Cap30 adds ~8.6 dB of quiet-region noise attenuation but changes pooled WER by +1.21 pp; white-versus-colored variability makes it appropriate as a *user-selectable comfort option*, not an automatically validated default.
- **At +5 dB:** cap20–30 is a credible comfort range; cap30 yielded ~9.2 dB greater quiet-region attenuation at essentially the same pooled WER (−0.40 pp), but its per-noise-family WER ranking reverses. Listener preference is not yet measured.
- **Avoid making cap35 a default:** it increases noise attenuation but did not establish a WER benefit over cap20 or cap30, and worsened average WER at 0 dB.

## Limitations and next gate

This test uses **one scored utterance per speaker**, only **four validation speakers**, 3 SNR anchors, a single 2.7-kHz receive bandwidth, and synthetic Gaussian white/colored hiss. The sample does not support production-ready presets, reliable non-inferiority inference, or generalization to solar/furnace interference, weak overlapping voices, CW, burst noise, actual receiver AGC behavior, or all SNRs. The experimental STFT cap may not behave like a native model suppression control. Listening tests of consonants, modulation, and perceived “underwater” artifacts remain necessary. The companion offline page includes time-aligned FLAC outputs, with identical input gains.

Before integrating into v4.2.0, repeat the **frozen** direct cap15/20/30 candidates with more independent speakers, verify 2.4 and 3.0 kHz robustness, and conduct paired listening comparisons. In subsequent work, preserve the standard SNR grid (−10, −7.5, −5, −2.5, 0, +2.5, +5 dB) and use disjoint model-selection and confirmation data. Do not claim new results at those untested SNRs here.

## Files

`run_cap_tradeoff.py` / `deps/` (experimental inference), `corpus_manifest.json`, `analyze.py`, `validate_report.py`, `clean_control.py`, `audit.py`, `make_listening.py`; `frozen.json` (frozen choices); `development_complete.csv` and `development_summary.csv` (192 ASR measurements); `validation_complete.csv` and `validation_summary.csv` (208 measurements); `holdout_comparison.csv`, `paired_cluster_bootstrap.csv`, `clean_wer.csv`, `AUDIT.json`, `listening/index.html` and `listening/audio/*.flac`.

All detailed CSVs contain the **full reference and recognized transcript** for each measured comparison. The model weights and copyrighted LibriSpeech source corpus are not distributed with the scripts. Experiment code and result tables are intended for the private SSB Lab repository; binary listening samples remain in the user-visible archive.