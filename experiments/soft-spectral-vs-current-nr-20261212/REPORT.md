# Soft spectral filter vs current 15-step NR profile — 2026-12-12

## Result

This matched WRR screen does **not support replacing the current calibrated 15-step software NR profile with the new soft spectral filter as the general setting**. The current profile scored 47.94% weighted WRR. The best of the three tested soft spectral settings, level 7, scored 45.38%; the app default level 3 scored 43.18%.

Level 7 did recover more reference words than the profile at −10 and −5 dB, by 4.71 percentage points at each SNR. It scored lower at 0 and +5 dB and tied at +10 dB. The result suggests a possible low-SNR tradeoff, not an overall replacement.

**This is a comparison against the repository's calibrated software profile, not the IC-7300's physical NR output or verified firmware.** No paired radio NR-off/NR-on captures were available in this environment.

## Method

- Four frozen LibriSpeech-derived test utterances (speakers 121, 1221, 1284 and 1995); 85 reference words per SNR; Gaussian noise seed 0; 8 kHz mixtures band-limited to 300–3100 Hz.
- Six SNRs: +15, +10, +5, 0, −5 and −10 dB. The project's weighted WRR excludes +15 dB and weights −10/−5/0/+5/+10 dB as 10%/32.5%/32.5%/20%/5%.
- Methods: NR off; current calibrated 15-position profile from `experiments/nr-dial-refinement-20261211/previous_profile.json` (the profile retained in Git); new app soft spectral filter at levels 3, 7 and 10. The calibrated profile used the nearest realizable dial positions at each target SNR: levels 1, 4, 7, 9, 12 and 15, respectively.
- The soft filter levels were the app default, an intermediate setting and maximum: level 3 strength 0.14444, level 7 strength 0.65, level 10 strength 1.0. Receiver bandpass, blanker and notch stages were disabled. The worklet output used the app's 95% processed mix; its 2048-sample output delay was removed before resampling.
- Primary metric: pooled WRR = `100 × (N − substitutions − deletions) / N`, weighted across SNR cells as above. WRR does not penalize inserted words.
- ASR: verified base.en model and tokenizer hashes; Faster-Whisper 1.2.1, CTranslate2 4.8.5, CPU int8, beam 2, temperature 0, no VAD and no previous-text conditioning. NumPy 2.5.4 and SciPy 1.18.1. All methods were scored in the same runtime; the repository's frozen protocol names CTranslate2 4.8.4.
- The calibrated NR comparator is an offline soft-mask implementation with the project's 15-position profile. It is not a capture from the IC-7300 and does not reproduce verified firmware. The radio's built-in NR remains unmeasured here.

## WRR results

| Method | −10 dB | −5 dB | 0 dB | +5 dB | +10 dB | +15 dB* | Weighted WRR |
|---|---:|---:|---:|---:|---:|---:|---:|
| NR off | 0.00% | 14.12% | 47.06% | 80.00% | 92.94% | 88.24% | 40.53% |
| Current calibrated 15-step profile | 4.71% | 22.35% | 62.35% | 74.12% | 88.24% | 91.76% | **47.94%** |
| Soft spectral, level 3 (default) | 8.24% | 18.82% | 56.47% | 68.24% | 84.71% | 91.76% | 43.18% |
| Soft spectral, level 7 | 9.41% | 27.06% | 54.12% | 68.24% | 88.24% | 90.59% | 45.38% |
| Soft spectral, level 10 | 5.88% | 22.35% | 52.94% | 71.76% | 87.06% | 92.94% | 43.76% |

\* +15 dB is shown for completeness and is excluded from the weighted metric.

The current profile exceeded level 7 by 2.56 percentage points on weighted WRR and exceeded the default level 3 by 4.76 points. If only −10/−5/0 dB are pooled equally, level 7 scored 30.20% and the current profile 29.80%; that small difference comes from four utterances and should not be treated as a validated low-SNR advantage.

## Interpretation and limits

The result supports retaining the current software profile for now. It does not establish that it is better than the physical IC-7300 NR. The soft filter comparison tested levels 3, 7 and 10 rather than every point from 1 to 10, and the four-utterance, single-noise-seed screen is too small for a significance claim. Since WRR ignores insertions, repetitive ASR outputs at the lowest SNRs can still produce a high WRR; the WRR-only ranking should be read with that property in mind.

A direct hardware comparison needs the same radio input captured twice with IC-7300 NR off and on, at recorded NR setting(s), then scored alongside the new filter with the same beam-2 WRR protocol. Those paired captures are not present among the available inputs.

## Reproduction files

- `run_comparison.py`: local runner using the repository's current `optimize.py`, its retained `previous_profile.json`, the frozen ASR model, and exported app worklet outputs.
- `summary_by_snr.csv` and `weighted_wrr.csv`: pooled WRR tables.
- `observations.jsonl`: per-clip transcripts and alignment counts for all 120 method × clip × SNR observations.
- `manifest.json`: source/configuration hashes, settings and runtime versions.

The LibriSpeech archives, ASR weights and 48 kHz app worklet output files are external inputs and are not duplicated in this experiment folder.
