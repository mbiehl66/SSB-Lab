# Frequency-dependent input SNR pilot (2026-11-24)

324 mixtures from six reused test-clean utterances, six noises, -10/0/+10 dB,
0/1.5/10 s preroll. 54 noise-only controls (stationary/+6/+12 dB at 10 s).
48 kHz, 250–2950 Hz, 16384 Blackman FFT, 100 ms scans. Known component truth
is two-second local in-band SNR; evaluate at least 2 s into speech and true
local SNR >= -20 dB. 24 candidate variants: 12/24/48 equal-bin subbands,
2/4 s past windows, 20th percentile of non-overlapping 0.5 s mean powers,
noise power multiplier 1/1.15/1.3/1.5, uniform spectral-change guard. No VAD.

| Method | Availability % | Conditional MAE dB | Cold start availability % | Noise-only false >= -5 dB % |
|---|---:|---:|---:|---:|
| guarded baseline | 20.24 | .41 | .02 | 0 |
| 24 bands/4s/1 | 60.00 | 4.36 | 40.29 | 22.59 |
| 48 bands/4s/1 | 64.66 | 3.78 | 45.26 | 28.24 |
| 48 bands/2s/1 | 65.22 | 5.19 | 65.49 | 8.22 |

48 bands/4s/1: 24.62% of valid estimates have absolute error >6 dB.
All 24 variants are worse than baseline conditional MAE; none recommended
for automatic control. Repeated development assets; correlated observations;
no claim about other noise-floor algorithms. Retain previous VAD-assisted
short-reference method; integration is a prototype with no live load tests.
Full Python benchmark and trial CSVs supplied as conversation artifact.
