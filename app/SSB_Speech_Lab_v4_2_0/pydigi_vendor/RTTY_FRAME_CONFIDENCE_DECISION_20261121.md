# RTTY frame-confidence experiment — decision, 2026-11-21

**Decision: DO NOT enable experimental RTTY frame gating in production.** The candidate decreases false decoding on noise-only input but degrades real on-air character recovery. The original/default RTTY decoder remains unchanged on the main digital development branch.

## Candidate

The optional `experimental_frame_gate` in `pydigi_vendor/modems/rtty_decoder_fixed.py` combines:
- Mark/space bit-decision contrast (mean absolute discriminator, candidate threshold 0.35).
- Tone energy in the selected mark/space pair relative to two adjacent guard frequencies (candidate threshold 2 dB). This is a *channel occupancy indicator*, **not calibrated SNR**.
- A short acquisition sequence of four plausible Baudot frames separated by approximately 7–9.25 bit periods, buffering tentative characters until lock.

Unlike QPSK, RTTY has no convolutional code and no Viterbi survivor-path metric. These checks can refuse to emit dubious characters, but they do not correct wrong bit decisions. The experiment flag defaults to **False**; the real receiver is not opted in.

## Whole-recording measurements — exact code on GitHub Actions

[Actions run 44923565867](https://github.com/mbiehl66/SSB-Lab/actions/runs/44923565867) decoded full WAVs from W6IWI. For the March and June repeated-FOX transmissions, **character error rate is estimated against a reconstructed reference**, *not a verified transcription*. In the April RY test, reference counts are R=1050 and Y=1050.

| Recording | Outcome | Current decoder | Experimental gate |
|---|---|---:|---:|
| March 40m (1,568.16 s) | Estimated CER | 33.6849% | **37.2603%** |
| March 40m | Complete FOX phrases | 24 | 24 |
| March 40m | `TEST DE W6IWI` headers | 46 | 46 |
| March 40m | Recovered characters | 6,022 | 4,759 |
| June 20m (2,325.6 s) | Estimated CER | 2.6301% | **3.8767%** |
| June 20m | Complete FOX phrases | 82 | 80 |
| June 20m | `TEST DE W6IWI` headers | 92 | 90 |
| June 20m | Recovered characters | 7,281 | 7,076 |
| April RY (565.632 s) | R characters | 968 | 956 |
| April RY | Y characters | 950 | 942 |
| April RY | `TEST DE W6IWI` headers | 19 | 19 |

The reported candidate is `min_frame_contrast=0.35`, `min_tone_to_guard_db=2`. Higher selectivity reduces output rather than restoring lost characters. The results consistently favour the baseline for text recovery. Note that the decoder's reported `frames_received` changes because the experimental gate suppresses candidate frames; it is not an independent ground-truth score.

## Noise-only negative controls

A 45-second seeded **broadband noise** input produced **79 false characters** with the baseline versus **0** with the candidate. A 45-second **channel-limited noise** input produced **82** versus **0**. A steady mark tone produced 0 in both.

However, the separate *six seeded 8-second controls* include a **narrowband noise failure** (seed 53): the experimental decoder emitted four characters `'X\\nIR'` in the specific automated test. Thus **false-positive rejection was not verified**. Threshold sweeps show zero false text in their own six samples with several thresholds, but this does not override the independent failing control.

**CI caveat:** Runs 44923565867 and earlier appeared green because the experimental regression step used `continue-on-error: true`. The test log explicitly states **FAILED (failures=1)** for `test_noise_only_rejected`; this was not a passing test. The workflow has subsequently been corrected to *fail* when a regression fails.

## Role of SSB Lab's displayed SNR

The UI-wide SNR display estimates inside-band power over a rolling background floor. It does **not** provide a calibrated signal-to-noise ratio for one specific 170-Hz RTTY mark/space pair or PSK carrier. A neighbour station, continuous signal or bandpass change may distort it. The candidate's mark/space-to-guard ratio is more channel-specific, but experiments show that using it for *character rejection* is counterproductive here.

## Recommendation for next algorithmic work

Keep the existing decoder and investigate **information recovery**, not only confidence-based suppression:
1. Fractional symbol-timing/clock recovery with continuous correction over a long transmission, including imperfect 1.5 stop-bit timing.
2. Soft mark-vs-space decisions over multiple samples per bit, and improved tracking/compensation of unequal tone amplitudes.
3. Adaptive carrier frequency/shift estimation for drift and modest tuning error, with explicit controls against adjacent-station lock.
4. Evaluate full-string edit distance/CER and correct full phrases on the same real waveforms, while measuring false characters per minute on noise-only files. Compare with fldigi on identical audio.

Do **not** enable a new RTTY threshold purely because it lowers the number of output characters. The desired effect is a lower edit distance against known text.

Sources: [RTTY fixed decoder](modems/rtty_decoder_fixed.py), [experiment test suite](../tests/test_rtty_frame_confidence.py), [full-tape comparison](../tests/benchmark_rtty_frame_full.py), [GitHub Action results](https://github.com/mbiehl66/SSB-Lab/actions/runs/44923565867).
