# SNR-mapped CF follow-up — 2026-12-14

20 new measured CF observations (four matched speakers × five SNRs) completed using the prespecified v4.6.02 app soft-mask profile from Git commit 5fe215e: levels 9/8/9/4/2 at −10/−5/0/+5/+10 dB. Same inputs, production AudioWorklet blob, 95% wet, ASR settings, and noise seeds as PROTOCOL.md; original raw and trained DPDF rows reused unchanged. No retuning. Four speakers overlap the previous eight-speaker calibration at speaker level, so this is not a fully speaker-independent validation. New observations completed with ASR threads 2 or 4; no runtime comparison. No app changes.

| SNR | CF level | NR off WRR | CF mapped WRR | DPDF-2 WRR | DPDF-8 WRR |
|---:|---:|---:|---:|---:|---:|
| -10 | 9 | 4.761905 | 7.619048 | 10.476190 | 17.142857 |
| -5 | 8 | 19.047619 | 35.238095 | 44.761905 | 47.619048 |
| 0 | 9 | 72.380952 | 77.142857 | 69.523810 | 76.190476 |
| 5 | 4 | 87.619048 | 86.666667 | 84.761905 | 87.619048 |
| 10 | 2 | 91.428571 | 92.380952 | 95.238095 | 92.380952 |

Use current Git weighted_metrics.py v2 (0.10/0.325/0.325/0.20/0.05). The prior comparison in this branch used historical v1 (0.05/0.35/0.35/0.20/0.05), so both are reported. Pooled all four clips within SNR; no trimming.

| Method | Weighted WRR v2 % | Weighted WRR v1 % | Weighted WER v2 % | Weighted noise-only attenuation v2 dB | Weighted SI-SDR improvement v2 dB |
|---|---:|---:|---:|---:|---:|
| NR off | 52.285714 | 54.333333 | 54.761905 | 0 | 0 |
| CF 3 | 57.833333 | 60.428571 | 51.952381 | 0.374308 | 3.901731 |
| CF 7 | 58.809524 | 61.619048 | 44.785714 | 0.648189 | 5.3364 |
| CF mapped | 59.238095 | 61.666667 | 44.238095 | 0.656996 | 5.384866 |
| DPDF-2 | 59.904762 | 62.238095 | 44.428571 | 19.963665 | 10.541825 |
| DPDF-8 | 64.095238 | 66.333333 | 42.785714 | 18.700756 | 10.961883 |

Four speakers, one Gaussian realization per speaker, no statistical superiority claim. CF mapped improves v2 weighted WRR by 1.405 points over level 3, 0.429 over level 7; trails DPDF-2 by 0.667 and DPDF-8 by 4.857. Noise-only attenuation measured early (2–3.75 s); not steady-state. SI-SDR is not SNR. DPDF inference uses uploaded 16 kHz ONNX weights rather than end-to-end GUI/native engine. Full local archive includes transcripts and reproducibility scripts. Prior report remains intact as fixed-level baseline.
