# WRR rescore of phase 13 (240 saved transcriptions)

Primary metric WRR = 100*(N-S-D)/N; WER and deletion rate secondary. Rescored references/hypotheses in dpdf16_expanded_validation.zip with the pilot's original word regex and RapidFuzz Levenshtein.editops. All 240 S+D+I totals agree with stored errors. Edit-distance alignment ties can affect the split into substitutions/deletions/insertions.

| Noise | SNR | Raw | Contest 20 | Contest 10 | Normal 20 | Normal 10 |
|---|---:|---:|---:|---:|---:|---:|
| Gaussian | -10 | 2.63 | 10.53 | 14.91 | 15.79 | 13.16 |
| Gaussian | 0 | 62.28 | 64.04 | 64.91 | 64.91 | 64.91 |
| Furnace | -10 | 35.09 | 46.49 | 46.49 | 46.49 | 47.37 |
| Furnace | 0 | 87.72 | 80.70 | 80.70 | 82.46 | 80.70 |
| Solar | -10 | 29.82 | 41.23 | 42.11 | 43.86 | 39.47 |
| Solar | 0 | 90.35 | 85.09 | 79.82 | 82.46 | 78.07 |
| Pooled (not operating-profile weighted) | | 51.32 | 54.68 | 54.82 | 55.99 | 53.95 |

Pooled counts N,S,D,I: raw 684,192,141,88; contest baseline 684,285,25,52; contest candidate 684,275,34,53; normal baseline 684,257,44,59; normal candidate 684,277,38,52. No new inference, no claim of equivalence. These are uncompensated profiles, VAD and trackers disabled.

User requested operating weights at -10/-5/0/+5/+10 dB: 5/32.25/32.25/20/10 percent. Sum 99.5%; pending clarification (32.5% each at -5 and 0 would sum to 100%). Earlier fine-tuning scorer used 5/35/35/20/5; do not silently reuse. Do not report a weighted score until the weight discrepancy is resolved and all five SNRs are measured. Preserve original WER report as secondary evidence.
