# Soft spectral filter vs. the pre-optimization 7300-mapped filter

**Run date:** 2026-12-12; +10 dB extension completed the same day  
**Git branch:** `comparison/spectral-mask-dpdf8-7300-20261212`  
**Primary score:** version 2 weighted WRR from [`evaluation/ssb-v1/weighted_metrics.py`](https://github.com/mbiehl66/SSB-Lab/blob/main/evaluation/ssb-v1/weighted_metrics.py)

## Correction to the earlier report

The previously reported 40.76% soft and 40.90% legacy figures were simple token-pooled results from only −10, −5, 0, and +5 dB. They were **not** the project's weighted WRR and must not be used as the headline comparison. The required +10 dB cell was missing, so a valid version 2 weighted score could not then be calculated. Those earlier values are withdrawn as the comparison result.

I completed +10 dB for the same eight passages, noise seed, filter arms, and ASR settings. I then applied the Git helper's fixed five-SNR weights: −10 dB 10%; −5 dB 32.5%; 0 dB 32.5%; +5 dB 20%; +10 dB 5%. I also applied the prose protocol's all-eight, per-processor trimmed-seven, and strict paired-seven reporting.

There is a mismatch in Git: [`docs/ASR_EVALUATION_PROTOCOL.md`](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/ASR_EVALUATION_PROTOCOL.md) describes a four-SNR primary grid, while the version 2 weighted helper explicitly requires five SNRs and errors when one is missing. Following the requested weighted protocol, this comparison includes +10 dB. The repository protocol documents should be reconciled so future runs do not inherit this ambiguity.

## Weighted comparison

The protocol's headline is the per-processor worst-WER-trimmed seven clips in each SNR bucket. The all-eight and strictly paired results are also shown. WRR does not penalize insertions; weighted WER is included as the required secondary measure.

| Evaluation set | Processor | Weighted WRR | Weighted WER |
|---|---|---:|---:|
| Trimmed seven | Pre-optimization 7300-mapped hybrid | 47.67% | 63.25% |
| Trimmed seven | App soft spectral, default level 3 | 43.85% | 67.03% |
| Trimmed seven | Post-hoc SNR-mapped soft profile | **47.87%** | **58.50%** |
| Paired seven | Pre-optimization 7300-mapped hybrid | 46.88% | 70.09% |
| Paired seven | App soft spectral, default level 3 | 44.46% | 114.39% |
| Paired seven | Post-hoc SNR-mapped soft profile | 46.88% | 59.84% |
| All eight | Pre-optimization 7300-mapped hybrid | 45.64% | 73.03% |
| All eight | App soft spectral, default level 3 | 43.80% | 110.19% |
| All eight | Post-hoc SNR-mapped soft profile | 46.14% | 66.22% |

The selected profile is only 0.21 percentage points above the legacy hybrid on the trimmed-seven weighted WRR and effectively tied on the paired set (−0.003 points). The app's default level 3 is 3.82 points below the legacy hybrid on the headline trimmed-seven score. Thus this run does not establish a reliable overall advantage for the new app filter over the pre-optimization software profile; the SNR-specific profile's small trimmed-set gain is not reproduced in the paired comparison.

The SNR-specific profile was selected from this same eight-speaker sweep by maximizing all-eight WRR separately at each SNR, with lower insertion-weighted WER as the tie-break. Its score is therefore post-hoc and optimistic; it needs a prespecified mapping and independent speakers/noise realizations for confirmation.

| SNR | Weight | Selected soft level | Soft WRR, trimmed seven | Legacy dial level | Legacy WRR, trimmed seven |
|---:|---:|---:|---:|---:|---:|
| −10 dB | 10.0% | 9 | 10.00% | 15 | 11.76% |
| −5 dB | 32.5% | 8 | 25.88% | 12 | 25.48% |
| 0 dB | 32.5% | 9 | 60.24% | 9 | 57.06% |
| +5 dB | 20.0% | 4 | 72.94% | 7 | 76.51% |
| +10 dB | 5.0% | 2 | 85.88% | 4 | 87.26% |

A mid-70% value can describe the +5 dB per-SNR cell (72.94% for this trimmed profile); the complete five-SNR weighted score is 47.87%. They are different summaries and should not be interchanged.

## Fixed soft levels

The weighted scores for all ten fixed app levels and all three evaluation sets are in [`weighted_wrr.csv`](weighted_wrr.csv). The best fixed level on the trimmed-seven weighted WRR was level 9 at 47.28%, below the legacy result of 47.67%. Level 3 remains the app default. Per-SNR selected settings and corresponding legacy levels/counts are in [`snr_mapped_soft_profile.csv`](snr_mapped_soft_profile.csv).

## Scope and method

- Eight LibriSpeech test speakers: 121, 1221, 1284, 1995, 260, 2830, 2961, and 3570; one passage per speaker; five SNR cells; Gaussian noise seed 0; no QSB.
- 480 scored conditions: raw, the legacy profile, and soft levels 1–10 for each passage/SNR. The same source passages and noise waveforms were used across processors.
- ASR was Faster-Whisper 1.2.1, CPU INT8, beam 2, temperature 0, English, no VAD, no previous-text conditioning. The same local model was used for every arm.
- The app filter was the copied 48 kHz worklet, 2048-sample path, 95% processed mix, with front-end filters disabled. The comparator was the repository's pre-optimization software hybrid using IC-7300 dial-mapped levels 15/12/9/7/4 from −10 through +10 dB. It was not a measurement of the physical IC-7300 firmware.
- Per-method trimmed-seven excludes each processor's worst-WER passage within each SNR. Paired-seven excludes the raw mixture's worst-WER passage at each SNR from every processor. Ties use the lexicographically first case ID.
- These are descriptive results from eight speakers and one noise realization. No significance test was run. The same-set profile selection can overstate its performance.

## Secondary diagnostics and DPDFNet-8

On speech-free noise at nominal 0 dB, mean attenuation was 9.85 dB for the legacy hybrid, 2.23 dB for app level 3, and 3.48 dB for app level 9. This diagnostic is separate from WRR and does not measure intelligibility.

There is no direct DPDFNet-8 WRR in this run. The inspected Git branches contained the ONNX app model but no native non-ONNX checkpoint; the prior ONNX Runtime attempt was blocked after an unverified external telemetry request. The physical IC-7300's built-in NR was not tested. The historical 56.80% DPDFNet-8 weighted score comes from a separate seven-speaker, three-seed benchmark and is not a matched comparator.

## Reproducibility files

- [`per_clip_results.jsonl.gz`](per_clip_results.jsonl.gz): per-passage hypotheses and S/D/I counts; includes input/output hashes.
- [`summary.csv`](summary.csv): all-eight, method-trimmed-seven, and paired-seven metrics by SNR and simple pooled diagnostic totals.
- [`weighted_wrr.csv`](weighted_wrr.csv): version 2 weighted WRR and WER for raw, each fixed soft level, legacy, and the selected profile.
- [`snr_mapped_soft_profile.csv`](snr_mapped_soft_profile.csv): per-SNR settings, counts, WRR/WER, and weighted totals.
- [`exclusions.csv`](exclusions.csv): method and paired exclusions, including ties.
- [`asr_cache.jsonl.gz`](asr_cache.jsonl.gz), [`noise_only_diagnostics.csv`](noise_only_diagnostics.csv), and [`manifest.json`](manifest.json).
- [`evaluate_protocol.py`](evaluate_protocol.py), [`weighted_metrics.py`](weighted_metrics.py), [`run_worklet.js`](run_worklet.js), and [`live_worklet.js`](live_worklet.js).
