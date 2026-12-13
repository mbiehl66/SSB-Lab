# App soft spectral filter vs. the optimized 7300 development profile

**Run date:** 2026-12-12  
**Git branch:** `comparison/spectral-mask-dpdf8-7300-20261212`  
**Primary score:** five-SNR weighted WRR from the Git version 2 helper

## Answer to the model question

Yes. The first comparison used the wrong 7300 reference profile. It loaded `legacy_reference/previous_profile.json`, the pre-optimization calibration, rather than the optimized development profile at `experiments/hybrid-anchor-calibration-20261212/profile.json`. The earlier table therefore understated the strongest 7300 development version. The ASR model was not the mismatch: all arms in this matched run used the same Faster-Whisper model, tokenizer, decoding settings, and runtime.

There is a second distinction: the app filter is not a direct port of the optimized 7300 hybrid algorithm. App v4.6.02 replaced the compound conventional chain with a separate soft spectral mask and mapped the older 15-position IC-7300 alpha progression onto levels 1–10. Its mask operates at 48 kHz with a 2048-sample frame. The optimized 7300 development filter uses a six-block hybrid PSD estimator and the calibrated mask-power profile at 8 kHz with a 256-point FFT and 64-sample hop. The app changelog describes the dial mapping as a strength guide, not a transfer of the 7300 filter or its WRR.

I added the optimized development profile as a matched arm, using its actual calibrated powers and estimator. The old profile remains in the results as a separate reference.

## Weighted comparison

The five-SNR weights are −10 dB 10%, −5 dB 32.5%, 0 dB 32.5%, +5 dB 20%, and +10 dB 5%. WRR excludes insertions; weighted WER includes them. Git's prose protocol still lists a four-SNR grid, while its version 2 weighted helper requires all five cells. This run includes +10 dB to calculate the required weighted score.

| Evaluation set | 7300 optimized development profile | App soft mask, default level 3 | App soft mask, post-hoc SNR profile | 7300 pre-optimization profile |
|---|---:|---:|---:|---:|
| Trimmed seven: weighted WRR / WER | **48.93% / 60.41%** | 43.85% / 67.03% | 47.87% / 58.50% | 47.67% / 63.25% |
| Paired seven: weighted WRR / WER | **47.89% / 62.32%** | 44.46% / 114.39% | 46.88% / 59.84% | 46.88% / 70.09% |
| All eight: weighted WRR / WER | **47.34% / 64.85%** | 43.80% / 110.19% | 46.14% / 66.22% | 45.64% / 73.03% |

The protocol headline is the per-processor trimmed-seven result. On that score, the optimized 7300 profile is 1.06 percentage points above the post-hoc soft-mask profile and 5.08 points above the app default. The optimized profile also leads on the paired-seven and all-eight WRR. The post-hoc soft profile was selected from this same eight-speaker sweep, which makes its score optimistic; it does not close the gap on the paired comparison.

## Per-SNR results for the trimmed-seven set

The soft levels below were selected by maximizing all-eight WRR separately at each SNR, with lower insertion-weighted WER as the tie-break. The 7300 levels and powers come from the preselected development profile.

| SNR | Weight | 7300 dial level | 7300 power | 7300 WRR | Soft level | Soft WRR |
|---:|---:|---:|---:|---:|---:|---:|
| −10 dB | 10.0% | 15 | 2.20 | 11.76% | 9 | 10.00% |
| −5 dB | 32.5% | 12 | 1.80 | 27.65% | 8 | 25.88% |
| 0 dB | 32.5% | 9 | 1.50 | 60.24% | 9 | 60.24% |
| +5 dB | 20.0% | 7 | 0.55 | **76.51%** | 4 | 72.94% |
| +10 dB | 5.0% | 4 | 0.30 | 89.17% | 2 | 85.88% |

Thus, the greater-than-70% figure is a per-SNR result at +5 dB, not the five-SNR weighted aggregate. In this matched test the optimized 7300 profile reaches 76.51% at +5 dB and 48.93% weighted WRR on trimmed seven. A separate Git development report also records 71.43% at 0 dB on its fresh-speaker subset; its overall weighted results use a different test set and should not be mixed with this one.

## Methods and limits

- Eight LibriSpeech test speakers (121, 1221, 1284, 1995, 260, 2830, 2961, 3570), five SNR cells, Gaussian noise seed 0, no QSB. All processors received matched passages and noise waveforms.
- 520 scored conditions: raw, app levels 1–10, the pre-optimization 7300 profile, and the optimized 7300 development profile.
- Same ASR model/tokenizer hashes and decoding settings across arms: Faster-Whisper 1.2.1, CPU INT8, beam 2, temperature 0, English, no VAD, no previous-text conditioning. This run used CTranslate2 4.8.5; Git's earlier 7300 development run used 4.8.4. All methods in this matched comparison used 4.8.5.
- The optimized 7300 profile was selected on separate development speakers and held fixed here. The soft SNR profile was selected on the eight test speakers, so it needs independent confirmation.
- “7300 optimized development profile” is a software candidate, not a recording or measurement of the physical IC-7300's firmware. No direct DPDFNet-8 score was produced in this run.
- Results are descriptive for eight speakers and one noise realization. No significance test or listening-comfort assessment was run.

## Reproducibility files

- [`per_clip_results.jsonl.gz`](per_clip_results.jsonl.gz): per-passage hypotheses and S/D/I counts for all 520 conditions.
- [`weighted_wrr.csv`](weighted_wrr.csv): weighted WRR and WER across all five SNRs, for each fixed method and evaluation set.
- [`snr_mapped_soft_profile.csv`](snr_mapped_soft_profile.csv): selected soft levels and matched optimized/legacy 7300 per-SNR results.
- [`summary.csv`](summary.csv), [`exclusions.csv`](exclusions.csv), [`asr_cache.jsonl.gz`](asr_cache.jsonl.gz), and [`manifest.json`](manifest.json).
- [`optimized_7300_profile.json`](optimized_7300_profile.json): exact profile used for the corrected 7300 arm.
- [`evaluate_protocol.py`](evaluate_protocol.py), [`weighted_metrics.py`](weighted_metrics.py), and [`live_worklet.js`](live_worklet.js).
