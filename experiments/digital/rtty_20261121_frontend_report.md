# RTTY front-end and bit-recovery audit — 2026-11-21

**Status:** Experimental. Production, PSK, transmit, AFC, and default receiver settings are unchanged.

## Method and limitations

Original W6IWI mono 8kHz on-air WAVs, full durations, fixed tuning: March 40m mark/space 2047/2215Hz; June 20m 2122/2292Hz; April 20m 2118/2288Hz. All variants use identical recordings and chunk sizes.

March and June edit-distance CERs are against a reconstructed 100-line, 7,300-character Quick Brown Fox reference; they are **not validated against independently transcribed sent text**. The April R/Y counts are not CER. These same recordings informed earlier algorithm development, so the parameter grid is in-sample and exploratory.

Only three settings change: causal mark/space equalization time constant, discriminator smoothing duration, and the central-bit integration window.

## All 11 configurations, same full recordings

| Configuration | March estimated CER | June estimated CER | April R / Y | Noise false characters: wideband / filtered |
|---|---:|---:|---:|---:|
| baseline (24s, 7ms, 0 bits) | 33.6849% | 2.6301% | 968 / 950 | 79 / 83 |
| soft35_control (24s, 7ms, 0.35 bits) | 32.8356% | 2.6164% | 957 / 936 | 79 / 84 |
| tau06 (6s, 7ms, 0.35 bits) | 33.0685% | 2.8630% | 953 / 931 | 72 / 84 |
| tau12 (12s, 7ms, 0.35 bits) | 32.7945% | 2.4247% | 956 / 938 | 77 / 84 |
| tau48 (48s, 7ms, 0.35 bits) | 32.9589% | 2.6575% | 954 / 933 | 79 / 85 |
| smooth04 (24s, 4ms, 0.35 bits) | 34.3973% | 2.0137% | 948 / 914 | 94 / 86 |
| smooth09 (24s, 9ms, 0.35 bits) | 32.4521% | 2.5616% | 961 / 945 | 79 / 81 |
| tau06_s04 (6s, 4ms, 0.35 bits) | 34.6027% | 2.9041% | 943 / 912 | 94 / 88 |
| tau12_s04 (12s, 4ms, 0.35 bits) | 34.3014% | 2.4658% | 948 / 916 | 94 / 86 |
| tau12_s09 (12s, 9ms, 0.35 bits) | 32.5068% | 2.3562% | 957 / 942 | 79 / 82 |
| tau48_s04 (48s, 4ms, 0.35 bits) | 34.3014% | 2.6849% | 948 / 913 | 95 / 85 |

The continuous mark-only tone produced zero characters for every method. Each Gaussian noise control is a fixed-seed, 45-second deterministic signal, not a representative on-air sample.

The lowest combined FOX edit distance in this grid was **tau12_s09**: 2,651 baseline edits versus 2,545, 106 fewer edits (~4.0% relative improvement) across the two reconstructed 7,300-character tapes. The simpler smooth09 candidate had 95 fewer edits and slightly higher April R/Y counts. The best isolated June setting, smooth04, materially worsened March and April, and therefore is not a robust general replacement.

Neither leading method resolves the high March fading-related error rate (still ~32.5% estimated CER) or the large number of noise-only false characters.

## Independent known-text synthetic FSK

12 deterministic signal classes per receiver: clean short/medium/long, 0/+5dB AWGN, ±15Hz tone offset crossed with ±1000ppm clock deviation, unequal mark/space power, and two synthetic deep fades with independent noise added after fading. The same known transmitted text is used for exact CER comparison. Streaming is checked with 8,192-sample versus 311-sample chunks.

| Receiver | Exact across 10 non-fading cases | 0dB nominal artificial fade edits | +5dB nominal artificial fade edits | Chunk-state mismatches |
|---|---:|---:|---:|---:|
| Baseline | 10/10 non-fading exact | 263 | 166 | 0/12 |
| smooth09 | 10/10 non-fading exact | 272 | 133 | 0/12 |
| tau12_s09 | 10/10 non-fading exact | 272 | 137 | 0/12 |

Both candidates passed the ten non-fading exact-reference tests and were chunk-invariant, but they worsened the harsher 0dB synthetic fade, while reducing the +5dB fade edits. These fades are constructed test cases, not a statistically representative HF channel model.

## Engineering decision

**Do not replace the production baseline.** Keep the two candidates opt-in on this experimental branch until independent held-out real QSO material and a controlled fldigi/2Tone comparison are available. The earlier unsuccessful frame-confidence gate remains rejected. Do not mistake these descriptive in-sample counts for statistically validated improvement.

Source and test provenance remain under GPLv3-or-later terms from ckoval7/pydigi. The PSK receive/transmit branches were not modified.

## Reproduction and permanent records

- Machine-readable full results: experiments/digital/rtty_20261121_frontend_results.json
- Front-end grid: app/SSB_Speech_Lab_v4_2_0/tests/benchmark_rtty_frontend_grid.py
- Independent synthetic audit: app/SSB_Speech_Lab_v4_2_0/tests/benchmark_rtty_frontend_candidate_stress.py
- Workflow: .github/workflows/rtty-front-end-grid.yml
- Completed CI: https://github.com/mbiehl66/SSB-Lab/actions/runs/44925487818
- W6IWI audio sources: https://w6iwi.org/rtty/audio/

- march raw WAV SHA-256: 2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6
- june raw WAV SHA-256: cb4f117b3c4adbeb428f00dc51d06622f793400ab6323eb5520c5b94f5f26484
- april raw WAV SHA-256: 293b3cf6d82410f46ca028f9fe66351fc659fb4e3ad6ccaf5d864cc4ccc52027
