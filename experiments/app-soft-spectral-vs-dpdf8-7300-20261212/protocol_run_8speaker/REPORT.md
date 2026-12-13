# Soft spectral filter vs pre-optimization 7300-mapped filter

**Run date:** 2026-12-12  
**Protocol:** [`docs/ASR_EVALUATION_PROTOCOL.md`](../../../docs/ASR_EVALUATION_PROTOCOL.md), effective 2026-11-08  
**Primary metric:** WRR = `100 × (N − S − D) / N`

## Result

The earlier fixed-level comparison did not test an SNR-specific soft spectral profile, so it cannot establish that the optimized spectral filter is worse. The legacy comparator already used different 7300-mapped settings at each SNR. The exhaustive soft-filter sweep can be post-hoc mapped to SNR as described below; that profile scores 40.76% pooled WRR, versus 40.90% for the legacy profile. In the strict paired-seven check, the same mapped soft profile scores 40.87%, versus 41.48% for the legacy profile.

The per-SNR soft profile was selected from the same eight-speaker test outcomes used to score it, so its WRR is optimistic and requires independent validation. The single fixed app default (level 3) did score below the legacy profile: 38.45% versus 40.90% pooled WRR. That fixed-setting result is not a test of the mapped configuration.

The app filter reduced speech-free Gaussian noise less than the legacy profile: 2.23 dB at default level 3 and 3.48 dB at level 9, compared with 9.85 dB for the hybrid profile. The comparator is a repository software profile mapped to the IC-7300 dial, not a measurement of the physical radio.

**Corrected interpretation:** this run does not show that an SNR-mapped soft spectral profile is meaningfully worse than the legacy software profile; the post-hoc pooled WRR values are nearly tied. It also does not establish superiority, because the soft map was selected and evaluated on the same passages. No conclusion about the physical IC-7300's built-in NR is possible from these software results. A direct DPDFNet-8 comparison remains incomplete.

## Per-SNR soft profile derived from the sweep

For each SNR, I selected the soft level with the highest WRR across levels 1–10. Exact WRR ties were broken by lower insertion-weighted WER_i2. This gives a post-hoc profile of level 9 at −10 dB, level 8 at −5 dB, level 9 at 0 dB, and level 4 at +5 dB. The legacy profile uses levels 15, 12, 9, and 7 at those same SNRs.

| SNR | Soft level | Soft WRR | Legacy 15-step level | Legacy WRR |
|---|---:|---:|---:|---:|
| −10 dB | 9 | 10.33% | 15 | 10.87% |
| −5 dB | 8 | **25.00%** | 12 | 23.37% |
| 0 dB | 9 | **57.61%** | 9 | 54.35% |
| +5 dB | 4 | 70.11% | 7 | **75.00%** |
| All four SNRs pooled | 9 / 8 / 9 / 4 | 40.76% | 15 / 12 / 9 / 7 | **40.90%** |

The same mapped profile gives paired-seven WRR of 40.87% versus 41.48% for the legacy profile. The selected settings and counts are in [`snr_mapped_soft_profile.csv`](snr_mapped_soft_profile.csv). Because the SNR-specific levels were selected using the same test set, these numbers are a development result, not an unbiased head-to-head estimate. A prespecified map should be evaluated on new speakers and noise realizations before making a replacement decision.

## Relationship to earlier spectral-filter results

The archived compact soft-mask pilot reports WRR of 77.65% (`SoftMask-256-p1`) and 81.18% (`SoftMask-256-p1.5`) at +5 dB, but its six-SNR mean for the stronger mask is 58.63%, not a mid-70% overall result. The older app-level screen reports 45.38% weighted WRR for soft level 7. I did not find a stored all-SNR overall WRR in the mid-70s; a mid-70s figure in the archived results is a per-SNR result or belongs to a different run.

Those offline pilot scores are not a direct baseline for this app run. The pilot used centered 8 kHz processing with `N=256`, `H=64`; the app integration uses causal 48 kHz processing with `N=2048`, `H=512`, the app noise estimator, and 95% processed mix. The [integration note](../../../experiments/compact-soft-mask-20261211/APP_INTEGRATION.md) explicitly warns that the offline pilot WRR does not transfer to the live app implementation. The current test also uses eight speakers, four SNRs (−10/−5/0/+5 dB), and one Gaussian-noise seed; its 40.76% is pooled over all four SNRs, while the +5 dB cell of the mapped soft profile is 70.11%.

## All eight speakers: fixed soft level WRR by SNR

The same eight speakers, passages, and Gaussian noise waveforms were used for all methods. Each SNR bucket contains 184 reference words.

| Method | −10 dB | −5 dB | 0 dB | +5 dB | All four SNRs pooled* |
|---|---:|---:|---:|---:|---:|
| Raw / NR off | 1.09% | 14.13% | 42.93% | 72.83% | 32.74% |
| 7300-mapped legacy hybrid, pre-optimization | **10.87%** | 23.37% | 54.35% | **75.00%** | **40.90%** |
| Soft spectral level 1 | 3.80% | 16.30% | 54.89% | 69.57% | 36.14% |
| Soft spectral level 2 | 4.89% | 15.22% | 54.89% | 69.02% | 36.01% |
| **Soft spectral level 3 (default)** | 7.61% | 20.65% | 56.52% | 69.02% | 38.45% |
| Soft spectral level 4 | 7.07% | 17.93% | 52.17% | 70.11% | 36.82% |
| Soft spectral level 5 | 2.72% | 20.65% | 54.35% | 68.48% | 36.55% |
| Soft spectral level 6 | 8.15% | 17.93% | 57.07% | 66.85% | 37.50% |
| Soft spectral level 7 | 9.24% | 18.48% | 57.07% | 65.76% | 37.64% |
| Soft spectral level 8 | 10.33% | **25.00%** | 54.89% | 67.39% | 39.40% |
| Soft spectral level 9 | 10.33% | 24.46% | **57.61%** | 67.93% | **40.08%** |
| Soft spectral level 10 | 9.78% | 22.28% | **57.61%** | 70.11% | 39.95% |

\*The pooled column is a simple token-weighted total across the four buckets, not an SNR-weighted project score. Per-SNR WRR is the primary comparison.

The default level 3 was below the hybrid at −10, −5, and +5 dB, and above it at 0 dB. At +5 dB, the hybrid exceeded the best soft level by 4.89 percentage points. The strongest soft-filter WRR occurred at levels 8–10 in some low or moderate SNR buckets, but those gains did not carry through the full grid.

## Common-exclusion and trimmed checks

The strict paired-seven set drops the same raw worst-WER passage in each SNR bucket for every method.

| Method | −10 dB | −5 dB | 0 dB | +5 dB | Pooled WRR |
|---|---:|---:|---:|---:|---:|
| Raw / NR off | 1.18% | 13.86% | 45.29% | 75.80% | 33.33% |
| 7300-mapped legacy hybrid, pre-optimization | **11.76%** | 23.49% | 57.06% | **75.80%** | **41.48%** |
| Soft spectral level 3 (default) | 8.24% | 19.88% | 58.24% | 70.06% | 38.61% |
| Soft spectral level 8 | 10.00% | **25.30%** | 58.24% | 68.79% | 40.12% |
| Soft spectral level 9 | 10.00% | 24.70% | **58.82%** | 68.15% | 39.97% |
| Soft spectral level 10 | 9.41% | 22.29% | **58.82%** | 69.43% | 39.52% |
| Post-hoc mapped soft profile (9 / 8 / 9 / 4) | 10.00% | **25.30%** | **58.82%** | 71.34% | 40.87% |

For completeness, the next table pools each protocol set across SNR. In the method-trimmed column, each method independently excludes its worst-WER clip per bucket. The paired-seven column uses the same raw-selected exclusion for every method.

| Method | All-eight WRR | Method-trimmed-seven WRR | Paired-seven WRR | All-eight WER_i2 | Paired-seven WER_i2 |
|---|---:|---:|---:|---:|---:|
| Raw / NR off | 32.74% | 33.33% | 33.33% | 125.68% | 79.94% |
| 7300-mapped legacy hybrid, pre-optimization | **40.90%** | **42.84%** | **41.48%** | **106.66%** | **96.83%** |
| Soft spectral level 3 (default) | 38.45% | 39.22% | 38.61% | 195.24% | 208.30% |
| Soft spectral level 5 | 36.55% | 38.31% | 36.65% | 111.01% | 77.83% |
| Soft spectral level 8 | 39.40% | 40.83% | 40.12% | 112.50% | 80.09% |
| Soft spectral level 9 | 40.08% | 41.57% | 39.97% | 108.83% | 81.45% |
| Soft spectral level 10 | 39.95% | 41.12% | 39.52% | 113.86% | 83.41% |

`WER_i2 = 100 × (S + D + 2I) / N` is the insertion-weighted secondary metric in [`DECODE_POLICY.md`](../../../experiments/ssb-speaker-disjoint/DECODE_POLICY.md). Some levels generated substantial insertion bursts on individual passages. Level 3's WER_i2 was much higher than the hybrid's, despite a smaller WRR gap. The per-clip hypotheses are preserved for inspection; the ASR measures transcript recovery, not human intelligibility directly.

## Speech-free noise diagnostic

For each of the eight test noise waveforms at nominal 0 dB, attenuation is the RMS input-to-output level change. Burstiness is `20 log10(P95 / median)` of non-overlapping 100 ms output-frame RMS values. This secondary metric is descriptive and separate from the WRR protocol.

| Method | Mean noise attenuation | Mean burstiness |
|---|---:|---:|
| Raw / NR off | 0.00 dB | 0.43 dB |
| 7300-mapped legacy hybrid, pre-optimization | 9.85 dB | 4.22 dB |
| Soft spectral level 3 (default) | 2.23 dB | 2.00 dB |
| Soft spectral level 8 | 3.34 dB | 3.49 dB |
| Soft spectral level 9 | 3.48 dB | 3.74 dB |
| Soft spectral level 10 | 3.61 dB | 3.97 dB |

## DPDFNet-8 status

The app model in Git is [`dpdfnet8_ssb_step1000.onnx`](../../../app/SSB_Speech_Lab_v4_2_0/ssb/suppression/neural/models/dpdfnet8_ssb_step1000.onnx), SHA-256 `cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37`. I inspected the comparison branch, the DPDFNet-8 streaming experiment branch, and the DPDF fine-tuning branch. They contain the ONNX app model and source definitions, but no native non-ONNX DPDFNet-8 checkpoint; the [fine-tuning README](../../../experiments/dpdfnet-ssb-finetune-20261109/README.md) also records that checkpoint files are unavailable. The earlier ONNX Runtime attempt was blocked by the execution safety review after it attempted an external Microsoft telemetry request whose payload could not be verified. I did not retry ONNX Runtime or execute the model with another runtime. This report therefore contains **no direct DPDFNet-8 WRR**.

Git's historical DPDFNet-8 report gives a five-SNR reweighted WRR of 56.80% from a separate seven-speaker, three-seed benchmark. It is not a matched score and must not be ranked against the results above. See [`experiments/dpdfnet-ssb-finetune-20261109/README.md`](../../../experiments/dpdfnet-ssb-finetune-20261109/README.md).

## Protocol and implementation

- Eight distinct test speakers: 121, 1221, 1284, 1995, 260, 2830, 2961, and 3570; one scored passage per speaker; nominal SNRs −10, −5, 0, and +5 dB; no QSB; Gaussian noise seed 0.
- Each complete passage, including the preceding 10-second filter warm-up context, was processed. ASR received only samples from the Git case `offset` onward, aligned to the reference passage. An initial harness pass sent the warm-up context to ASR; it was discarded and the results in this report use the corrected scoring window.
- The same 300–3100 Hz band-limited mixtures were used for every processor. Measured SNR differed from nominal by at most 0.000002 dB.
- ASR: Faster-Whisper 1.2.1, CPU INT8, beam 2, temperature 0, English, no VAD, no previous-text conditioning. Model SHA-256 `2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef`; tokenizer SHA-256 `929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df`. Runtime CTranslate2 was 4.8.5; the frozen protocol specifies 4.8.4. All competitors in this run used the same runtime.
- Soft filter: the exact app worklet at 48 kHz, regular 2048-sample path, 2048-sample alignment delay removed, 95% processed mix, spectral stage only. Blanker, bandpass, notch, and gate disabled to isolate noise suppression. All user-facing levels 1–10 were tested; level 3 is the app default. Exact control strengths are in [`manifest.json`](manifest.json).
- Legacy comparator: repository's previous manual-dial hybrid PSD estimator/profile, using the nearest saved IC-7300 calibration point at each nominal SNR (dial levels 15, 12, 9, and 7 for −10, −5, 0, and +5 dB). This is the pre-optimization software reference, **not** a recording or reverse-engineered copy of physical IC-7300 firmware.
- There are 384 scored audio conditions (12 arms × 32 speaker/SNR cells) and 96 speech-free noise diagnostic rows. Results are descriptive for eight speakers and one noise realization per passage; no formal significance test was run.

## Reproducibility files

- [`per_clip_results.jsonl.gz`](per_clip_results.jsonl.gz): passage hypotheses, S/D/I counts, references, speaker IDs, nominal/measured SNRs, and input/output hashes. Decompress with `gzip -dk per_clip_results.jsonl.gz` for the plain JSONL file.
- [`snr_mapped_soft_profile.csv`](snr_mapped_soft_profile.csv): post-hoc per-SNR soft level selection and matched legacy-profile counts, including the strict paired-seven check.
- [`asr_cache.jsonl.gz`](asr_cache.jsonl.gz): cached ASR outputs used by the runner. Decompress with `gzip -dk asr_cache.jsonl.gz` before rerunning if you want the runner to reuse these transcriptions.
- [`summary.csv`](summary.csv): all-eight, method-trimmed-seven, and paired-seven results by SNR and pooled over SNR.
- [`exclusions.csv`](exclusions.csv): worst-WER clip IDs, tie cases, and common raw-worst exclusions. Ties are resolved by lexicographically first case ID.
- [`noise_only_diagnostics.csv`](noise_only_diagnostics.csv): per-speaker noise attenuation and burstiness.
- [`manifest.json`](manifest.json): protocol, model hashes, runtime, filter settings, and source details.
- [`evaluate_protocol.py`](evaluate_protocol.py), [`run_worklet.js`](run_worklet.js), and [`live_worklet.js`](live_worklet.js): local runners and copied app worklet source.
- [`legacy_reference/`](legacy_reference/): copied pre-optimization implementation and profile for the 7300-mapped comparator.
