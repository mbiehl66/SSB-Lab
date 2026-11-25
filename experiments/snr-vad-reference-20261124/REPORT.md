# VAD-assisted input SNR reference acquisition — pilot (2026-11-24)

## Design

324 matched mixtures: six reused LibriSpeech utterances, six noise recordings (Gaussian, Furnace 1, 2a, 3, Solar 1, 2), -10/0/+10 dB nominal mixture SNR, 0/1.5/10 s noise preroll. 54 controls: six noises x three offsets x stationary/+6/+12 dB step. 15,822 eligible 100-ms observations per method; truth is two-second in-band speech/noise energy ratio from separate components. Evaluated from 2 s after speech onset, true local SNR >= -20 dB. Noise controls scored from 2 s after step. Conditional MAE and coverage must be interpreted together.

Used actual v7 CNN-GRU model from project archive (SHA256 e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0), 100 ms packet-wise resampling, 128-frame past-only model history. Batch replay of probabilities checked against VADStream on 40 Furnace 3 packets: max difference 7.45e-8. Python reference-estimator replay, not live JS/browser parity.

Candidate adds a shorter acquisition window ONLY when no stable reference is available; requires the existing energy stability guard and raw VAD probability <= threshold throughout the candidate window plus 300 ms preceding context (extra initial warm-up). Existing 4 s reference learning and update, two-second energy excess, uniform gain-step guard and expiry retained. VAD-assisted 1 s and 2 s candidates, thresholds .1/.3/.5; no-VAD comparisons ignore probabilities but otherwise retain shortened-window timing.

## Results

| method | valid / 15822 | coverage % | conditional MAE dB |
|---|---:|---:|---:|
| baseline | 3203 | 20.24 | .409 |
| 1s without VAD | 9367 | 59.20 | 1.645 |
| 2s without VAD | 4182 | 26.43 | 1.134 |
| 1s VAD .10 | 3315 | 20.95 | .552 |
| 2s VAD .10 | 3211 | 20.29 | .426 |
| 1s VAD .30 | 4934 | 31.18 | .459 |
| 2s VAD .30 | 3208 | 20.28 | .413 |
| 1s VAD .50 | 5256 | 33.22 | .483 |
| 2s VAD .50 | 3215 | 20.32 | .412 |

| preroll | baseline coverage % | VAD .50 1s coverage % | baseline MAE dB | VAD .50 MAE dB |
|---|---:|---:|---:|---:|
| none | .02 | 1.57 | 1.045 (one reading) | 3.230 |
| 1.5s | .27 | 37.22 | 2.187 | .502 |
| 10s | 60.45 | 60.86 | .401 | .400 |

| noise | baseline coverage % | VAD .50 1s coverage % |
|---|---:|---:|
| Gaussian | 31.25 | 65.23 |
| F1 | 26.20 | 26.73 |
| F2 | 0 | 0 |
| F3 | 27.76 | 60.64 |
| Solar1 | 7.81 | 7.81 |
| Solar2 | 28.44 | 38.91 |

Noise-only false estimates >= -5 dB: baseline and all VAD variants 0% in scored controls; 1s without VAD 5.76% stationary, 28.33% +6 dB step, 28.33% +12 dB step. No method reported >= +5 dB in eligible speech frames whose true local SNR was <0 dB. This is not a guarantee beyond the sample.

## Decision

Keep the current live estimator unchanged. Retain 1s .30 and .50 as experimental candidates: meaningful gain for brief speech-free gaps but not continuous-speech cold starts or Furnace 2a. Without VAD, shorter acquisition introduces false references. VAD itself often misses very weak speech and falsely detects some structured noise. Existing output/gain VAD uses a different reference path; its decisions are not equivalent to pre-front-end raw input. Before integration add an independent sample-aligned raw-AF VAD tap (no audible delay), reject stale/missing decisions, measure CPU/load and audio timing, and test independent longer conversations with fading/AGC/noise changes. No output meter or automatic policy changes in this commit.

Limitations: reused materials and repeated noise clips, six speakers, three SNR levels, correlated observations, short clips, not independent validation; no live-browser or headless server test. Per-trial data and replay scripts preserved in conversation artifact SSB_SNR_VAD_pilot.zip.
