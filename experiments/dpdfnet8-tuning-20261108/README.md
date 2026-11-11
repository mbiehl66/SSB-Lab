# DPDFNet-8 tuning and latency notes (2026-11-08)

Same protocol as the speaker-disjoint studies: locked speakers 3570/4077, two
clips, four noise seeds, trimmed buckets (8 samples, worst dropped), decode at
beam=2 per `experiments/ssb-speaker-disjoint/DECODE_POLICY.md`.

## Wet/dry blend

`dpdfnet8_blend:wet=w` mixes `w·enhanced + (1-w)·input`.

| wet | 0 dB WER | 0 dB WER_i2 | -5 dB WER | -5 dB WER_i2 |
|---|---|---|---|---|
| 0.60 | 65.4 | 74.0 | 103.1 | 125.3 |
| 0.75 (old app default) | 55.3 | 62.2 | 86.8 | 98.3 |
| 0.85 | 49.9 | 55.0 | 77.4 | 85.6 |
| 0.90 | 48.2 | 53.2 | 77.6 | 87.2 |
| **0.95** | **46.5** | **52.4** | **70.5** | **75.6** |
| 1.00 | 53.2 | 59.9 | 74.6 | 84.2 |

WER_i2 counts insertions twice. 0.95 is best on both metrics at both SNRs; 1.00
is worse than 0.95, consistent with over-suppression costing deletions
(deletions at 0 dB: 2.2 at 0.90, 2.9 at 0.95, 4.3 at 1.00).

**Recommendation: move the DPDF wet default from 75 % to 95 %**, keep 100 %
available manually. Operator listening practice already preferred 90-95 % and the
measurements agree; 100 % is measurably worse, 85 % and below are worse still.
Applied 2026-11-08 in the app: DPDF wet default 75 -> 95 %, and the mix slider
range narrowed from 0-100 % to 80-100 % (`interface.html`: engine selection and
range input). Verified in a headless browser against the running server:
range 80..100 step 5, DPDF selects 95, RNNoise 90, conventional 100.

## Full SNR grid (extended sweep)

0 and -5 dB: 8 samples per bucket; other SNRs: 6 samples (2 clips x 3 seeds).
One worst sample dropped per bucket. Beam=2.

Plain WER:

| wet | -10 | -7.5 | -5 | -2.5 | 0 | +2.5 | +5 |
|---|---|---|---|---|---|---|---|
| 0.85 | 107.3 | 85.0 | 77.4 | 60.8 | 49.9 | 35.9 | 26.3 |
| 0.90 | 93.5 | 95.2 | 77.6 | 59.3 | 48.2 | 34.9 | 24.2 |
| **0.95** | 93.7 | 85.0 | **70.5** | 59.6 | **46.5** | **32.7** | **23.7** |
| 1.00 | 95.8 | 84.5 | 74.6 | 62.0 | 53.2 | 35.6 | 27.2 |

Insertion-weighted WER (I x2):

| wet | -10 | -7.5 | -5 | -2.5 | 0 | +2.5 | +5 | sum |
|---|---|---|---|---|---|---|---|---|
| 0.85 | 127.2 | 91.8 | 85.6 | 70.2 | 55.0 | 39.7 | 29.2 | 498.7 |
| 0.90 | 98.8 | 113.7 | 87.2 | 67.9 | 53.2 | 39.2 | 26.4 | 486.4 |
| **0.95** | 103.2 | 93.7 | **75.6** | 68.0 | **52.4** | **37.1** | **26.2** | **456.2** |
| 1.00 | 110.7 | 94.0 | 84.2 | 69.2 | 59.9 | 39.6 | 30.6 | 488.2 |

0.95 wins four of seven SNRs outright and is within 1 pp at -2.5 dB; it is the
best aggregate by 30 points. 0.90 is second, 1.00 and 0.85 trail. The -7.5 dB
0.90 cell (113.7) is a single-sample outlier that survived the drop rule; with
six samples per bucket that cell is the least stable in the table.

## Latency facts (measured through the app's own backends)

Impulse delay at 48 kHz with 20 ms packets:

| Path | Delay | Composition |
|---|---|---|
| DPDFNet-8 | 50 ms | 10 ms packet + 40 ms model (2 × 20 ms window) |
| RNNoise pretrained | 20 ms | 10 ms packet + 10 ms frame |

The 40 ms model floor is structural: one 20 ms analysis window plus one 20 ms
overlap-add buffer. It cannot be reduced without retraining a shorter-window
model.

The UI additionally reports the **A/B stream buffer**, minimum 120 ms
(`neural_suppression.js:30`), so Casual neural is ≈170 ms with DPDFNet-8. That
delay line exists to align dry and enhanced audio for A/B; with A/B off it is
unnecessary. Dropping it to ~40 ms would cut Casual neural to ≈90 ms with no
quality change — a JS/product change, not a model change.

## Contest mode

Contest forces the conventional engine and the worklet's `fast_path`
(`latency_ms: 0`); neural processing is disabled by design, and selecting a
neural engine cancels Contest. There is therefore no 20 ms neural path in
Contest today. If neural processing is wanted at contest-grade latency, RNNoise
(20 ms measured) is the candidate; DPDFNet-8 cannot meet it.

## What was not tried

- ONNX quantisation for CPU: not needed, 4.6 ms per 20 ms packet already.
- The app's "neural frequency softening" and input peak conditioner as
  WER-relevant knobs — they are JS-side and would need an in-app measurement
  harness.
- Any change to trained weights. None available.
