# Completed five-SNR WRR screen — two-second warmup

120 matched conditions, 600 transcriptions, eight LibriSpeech test-clean speakers, three noise types, five SNRs. Same exact 16 kHz production checkpoint, noise recordings, utterances and ASR model as phase 13. Used benchmark_dpdf_wer_full.py (blob 36a349fa898cfb8c7fe2dde2e64ade9acc830546) and score_dpdf_wrr_full.py (blob b06caa459b0fd968955c41d633723eb88f43cd88). All 240 previous transcripts reused, 360 new transcriptions completed. Model, noise files and ASR hashes in phase 13 report. All 600 stored edit distances match recomputed S+D+I. Each noise/SNR/configuration cell has N=114 reference words. WRR excludes insertions. Weights 5/32.5/32.5/20/10%. Overall score pools three equally represented noise types within each SNR, not estimated prevalence in actual operating conditions.

## Weighted WRR (%)

| Noise | Raw | Contest 20 | Contest 10 | Normal 20 | Normal 10 |
|---|---:|---:|---:|---:|---:|
| Gaussian | 52.4123 | 55.5044 | 57.1491 | 56.7325 | 55.7895 |
| Furnace | 80.5921 | 78.4430 | 78.1579 | 79.2763 | 79.3421 |
| Solar | 82.1711 | 79.6711 | 77.7193 | 78.3114 | 76.9079 |
| All | 71.7251 | 71.2061 | 71.0088 | 71.4401 | 70.6798 |

Overall weighted WER: 31.8494 / 31.9883 / 32.5000 / 32.2880 / 32.7485%. Weighted DR: 6.1257 / 1.7836 / 2.1711 / 2.1418 / 2.1784%.

Paired speaker bootstrap (20,000 resamples; seed 20261124; eight clusters): candidate minus baseline WRR pp, percentile 95% intervals:
- Gaussian: contest +1.6447 [-0.5371,4.9010], normal -0.9430 [-4.5619,1.5652].
- Furnace: contest -0.2851 [-0.9653,0.0917], normal +0.0658 [-1.8751,2.0979].
- Solar: contest -1.9518 [-4.5796,0.3125], normal -1.4035 [-3.9224,0.7080].
- All: contest -0.1974 [-1.2467,1.1994], normal -0.7602 [-2.0526,0.2658].

No equivalence conclusion. Only eight independent utterances, one recording per interference type. VAD, automatic trackers and experimental startup compensation disabled. Two seconds noise-only before speech, 0.5 s after. These results are a short-warmup screen, NOT settled filter performance. Lower deletion rate with suppression is notable even though weighted WRR does not improve overall. No defaults changed. Full transcript JSON, scored.csv, manifest, weighted_summary.json, log and code exported in project file dpdf16_weighted_wrr_2s_validation.zip.

## Required subsequent evaluation protocol

User explicitly reminded us that filters need time to kick in. Use at least 10 seconds of uninterrupted noise-only settling before scored speech, with the actual filters enabled. Confirm stabilization from causal tracker status, notch locations/strength and suppression/gain diagnostics; record failures to lock rather than discarding them. For warmup-duration comparisons, use the same scored speech/noise segment and common immediately preceding noise history (short warmup is suffix of long warmup), same SNR and model; avoid confounding with a changed noise segment. Keep filters running across the speech onset, do not reset after warmup. Exclude warmup from ASR, align for measured signal delay, retain speech onset, and report cold start separately. If the available recording is too short for real contiguous warmup and test, flag it instead of silently looping. Compare tracker on/off, then evaluate VAD and compensated packet scheduling under representative conditions. Do not infer that 10 seconds always guarantees stability. No 10-second WRR results yet.
