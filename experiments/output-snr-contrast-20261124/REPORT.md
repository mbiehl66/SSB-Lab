# Output contrast meter — matched processing pilot, 2026-11-24

## Design

One five-second LibriSpeech speech excerpt (1320-122617-0003), 6 s noise
preroll, -10 and 0 dB nominal SNR, six existing noise samples plus Gaussian
with synthetic damped ringing impulses. Off/classic blanker for seven noises,
adaptive v3 additionally for impulsive noise. Six processing paths: no
enhancement, representative bandpass + fixed notch bank, CF, DPDFNet,
and each enhancement with the bandpass + notch bank. 180 processed mixtures,
90 processed stationary-noise controls, two estimators per trial (540 rows).
Classic and v3 blankers from the uploaded v4.2 source; CF source from the
earlier verified comparison, level 4 (mask .25, spectral .50, Wiener .10).
DPDFNet-2 8 kHz uploaded checkpoint, 95% wet, offline native-rate streaming.
Bandpass and static notches are representative, not the production adaptive
tracker; no speaker gain restoration or final limiter in replay. One speaker
and reused noise recordings; correlated samples, no independent validation.

Legacy meter: smoothed magnitude, lower spectral quartile times 4.4,
three-frame median and .22 s smoothing. Temporal meter: independent stable
4 s noise reference, 2 s mean excess power, uniform-change guard. Known
reference contrast is computed using output power in the final two seconds
of the six-second noise preroll as the denominator of the power-excess
ratio. Speech scoring begins two seconds after onset and local true input
SNR >= -20 dB. Conditional absolute errors must be interpreted together
with estimate availability; reference contrast itself is undefined for
non-positive excess. Contrast is NOT true post-enhancement SNR.

## Results

| Chain | Legacy contrast MAE dB | Temporal contrast MAE dB | Temporal coverage % |
|---|---:|---:|---:|
| bypass | 15.97 | .52 | 62.11 |
| band+notch | 15.68 | .56 | 55.56 |
| CF | 13.46 | 3.40 | 6.67 |
| DPDF | 11.17 | .15 | 46.67 |
| band+notch+CF | 13.98 | 3.56 | 5.33 |
| band+notch+DPDF | 9.97 | .16 | 50.00 |
| pooled | 13.32 | .53 | 37.72 |

Legacy: 5400/5400 numerical speech-window estimates, 4364 with defined
reference contrast. Temporal: 2037/5400 numerical estimates, all with
defined reference contrast. Noise-only false >= -5 dB: legacy 2400/3600
(66.67%), temporal 0/3600. By blanker off: 1200/1680 vs 0; classic:
1200/1680 vs 0; v3: 0/240 vs 0 (synthetic impulses only).
The temporal method's contrast error by blanker: .54/.55/.36 dB,
availability 37.50/35.00/58.33% respectively. These are not balanced
comparisons of blanker performance.

For DPDF alone, temporal contrast differs from clean-reference local SI-SDR
by 12.78 dB mean absolute difference over the 420 valid estimates.
Pauses are not necessarily representative of residual noise during speech.
SI-SDR with fixed bandpass/notches is also affected by phase distortion:
do not interpret those values as speech intelligibility or filter rankings.
No ASR or listening evaluation in this pilot.

## Implementation decision

Independent 16384-point unsmoothed final speaker-feed tap, before mute.
Output contrast and background RMS reference display, no input/control/VAD
dependency. Reset reference on effective filter configuration, tuning,
source, engine and output settings changes; preserve across individual
adaptive notch frequency updates. Never use output to control filters.
31 synthetic assertions passed, JS syntax checked. Output coverage under CF
is very poor at tested weak-signal settings. No claim of validated numerical
output SNR across all configurations. Need live browser and full production
gain-restoration/limiter, tracker and 16 kHz model evaluation; improve CF
measurement availability. No production merge. Full replay and CSV archive
provided in conversation.
