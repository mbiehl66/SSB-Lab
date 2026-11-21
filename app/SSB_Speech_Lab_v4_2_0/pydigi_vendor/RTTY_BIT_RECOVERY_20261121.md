# RTTY bit-recovery experiment — 21 November 2026

**Status: experimental branch only. Do not enable in production.**

The original RTTY decoder (without confidence gating or bit integration) was held unchanged as the baseline. The experiment tested improved recovery of actual mark/space decisions, rather than suppressing uncertain characters. All results are from the **exact staged SSB Lab RTTYDecoder** on raw 8-kHz W6IWI WAV files; no offline transcript was supplied to the decoder.

## Algorithms evaluated

1. **Soft integrate-and-dump:** average the normalized mark/space discriminator over the central 35%, 55% or 75% of each bit. Delay the decision by half the integration-window length to preserve the correct symbol centre. Filters, NCOs and framing state remain persistent across input chunks.
2. **Decision-directed early/late timing:** use observed data-tone transitions near the predicted boundaries to apply a bounded correction (gains 0.10 or 0.20) within a character, with a refractory period. Start-edge reacquisition remains unchanged for every character.
3. **Raw vs already-smoothed contrast:** compare integration before or after the existing 7-ms discriminator smoothing to distinguish useful evidence aggregation from excessive temporal smoothing.
4. **Adaptive fallback:** when the centre-sample discriminator is above a chosen confidence threshold (0.50 or 0.75), use the original centre sample; otherwise use integrated bit evidence. The centre sample is delayed so its timestamp aligns with the integrated window; no future symbol leaks into decisions.

All new constructor options default to disabled (`soft_bit_window=0`, `edge_timing_gain=0`, `bit_evidence_source="smoothed"`, `adaptive_decision_threshold=0`). No changes were made to the production receiver or application settings.

## Full W6IWI recordings (actual measured results)

The March and June tapes carry numbered repeated FOX phrases. CER is an **estimated full-stream Levenshtein character error rate against a reconstructed reference**, not a verified ground-truth transcript. April is a documented RY exercise; R and Y output counts do **not** establish character accuracy at their original positions. Compare full repeated phrases as a separate diagnostic.

| Candidate | March CER | March complete phrases | June CER | June complete phrases | April output R / Y | April headers |
|:--|--:|--:|--:|--:|--:|--:|
| **Baseline** | **33.6849%** | 24 | 2.6301% | **82** | **968 / 950** | 19 |
| Smoothed 35%-bit integration | **32.8356%** | **27** | 2.6164% | 80 | 957 / 936 | 21 |
| Smoothed 55%-bit integration | 33.6027% | 25 | **2.4247%** | 79 | 922 / 894 | 18 |
| Smoothed 55% + timing gain 0.10 | 33.0959% | 26 | **2.4110%** | 79 | 912 / 884 | 18 |
| Raw 35%-bit integration | 35.1918% | 19 | 3.6849% | 72 | 967 / **954** | **23** |
| Smoothed 35% + adaptive fallback 0.50 | 32.8356% | 27 | 2.6164% | 80 | 957 / 936 | 21 |
| Raw 35% + adaptive fallback 0.50 | 35.1507% | 19 | 3.3699% | 74 | 963 / 950 | 23 |

Full-recording lengths: March 1,568.16 s, June 2,325.6 s, April 565.632 s. The scripts also tested 75-second windows at predeclared early/middle/late positions and additional timing gains and integration widths.

**Interpretation:** 35%-bit smoothed integration improves March by 0.85 percentage points and produces three more exact complete phrases, but loses two completely correct June phrases and reduces the April R/Y counts. Wider windows and timing feedback improve June's estimated CER slightly but degrade April substantially. Raw evidence helps some April counts but is worse for March and June. The adaptive fallback did not deliver a useful compromise. No candidate demonstrates a consistent, credible full-tape accuracy benefit.

## Noise-only and original-regression controls

Each negative input was 45 seconds. False characters emitted in two cases:

| Candidate | Broadband Gaussian | 1.8–2.4 kHz channel-limited Gaussian | Continuous mark tone |
|:--|--:|--:|--:|
| Baseline | 79 | 83 | 0 |
| Smoothed 35% | 79 | 84 | 0 |
| Smoothed 55% | 90 | 91 | 0 |
| Smoothed 55% + timing gain 0.10 | 91 | 85 | 0 |
| Raw 35% | 74 | 91 | 0 |
| Smoothed 35% adaptive 0.50 | 79 | 84 | 0 |

None of these bit recovery methods is a carrier detector; noise-only false text remains an independent problem. It would be misleading to describe a smaller number of emitted characters as improved recovery.

The unchanged RTTY synthetic regression passed **9/9 tests**, and the new opt-in integration/timing regression suite passed **6/6 tests**, including clean/unequal-tone FSK, seeded 0 dB AWGN input, chunk-invariance, silence, and parameter guards. These do not supersede the less favourable full on-air comparisons.

## Decision and next direction

**Retain the existing RTTY receiver in production.** The tested integrate-and-dump, raw evidence and bounded timing feedback variants do not consistently improve actual RTTY character recovery across all three recordings. Do **not** copy the successful QPSK Viterbi-squelch treatment to RTTY: RTTY has no convolutional redundancy. Do **not** use the app's rolling wideband SNR meter as a direct per-character confidence threshold; it is not calibrated for the individual RTTY channel.

Further research should consider full-frame maximum-likelihood timing and polarity alignment, bit-level likelihoods combined across the complete 1-start/5-data/1.5-stop framing structure, and frequency drift correction, with independent recordings withheld from parameter tuning. Evaluation must retain full-stream CER, correct full phrases, RY counts, and noise-only false text.

## Reproduction

- [Actual decoder with opt-in recovery](modems/rtty_decoder_fixed.py)
- [Synthetic tests](../tests/test_rtty_soft_bits.py)
- [Full-tape and short-window benchmark](../tests/benchmark_rtty_soft_bits.py)
- [Successful GitHub Actions run 44924671072](https://github.com/mbiehl66/SSB-Lab/actions/runs/44924671072) with retained JSON, logs, and input SHA-256
- [Source audio and documented tests: W6IWI](https://w6iwi.org/rtty/audio/)
- [Baseline decoder's original W6IWI benchmark](../tests/benchmark_rtty_w6iwi.py)

The original pydigi-derived code retains GPLv3+ obligations.
