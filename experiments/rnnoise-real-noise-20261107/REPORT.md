# RNNoise on real uploaded noise: audiobook ASR comparison

**Date:** 7 November 2026  
**Status:** Completed exploratory comparison; no application settings or model weights were changed.

## Executive result

Across two held-out audiobook speakers, four uploaded noise recordings, and input SNRs of −5 and 0 dB, none of the RNNoise variants improved pooled ASR WER over the matched raw mixture. Stock RNNoise reduced quiet-region RMS substantially, but also lowered active-speech level and increased WER. The SSB-trained-from-scratch model reduced less noise and had higher WER than stock RNNoise. The onset-floor correction was the best RNNoise variant in the no-front-end path, but remained well behind raw audio.

The no-front-end raw baseline pooled to **20.05% WER**. Stock RNNoise scored **40.71%**, the SSB-trained model **47.70%**, fast-rise **44.75%**, and onset-floor **38.54%**. Each pooled score covers 3,088 reference words.

## Design and scoring

- Speech: two held-out LibriSpeech clips, `test_260_123286_0000` (speaker 260; 79.4 s) and `test_3729_6852_0000` (speaker 3729; 88.6 s).
- Noise: `Solar noise 1a`, `Solar noise 2a`, `Furnace noise 1`, and `Furnace noise 2a`. Each recording was repeated with a deterministic cyclic offset to cover the speech clip. Solar 2a was included because RNNoise does not require the blanker’s 10-second tracking period.
- SNRs: −5 and 0 dB, set and checked over the scored speech interval.
- Two matched input paths: no front-end filtering, and a soft 250–2,950 Hz fourth-order Butterworth band-pass. No blanker, gate, AGC, conventional suppressor, or dry/wet mixing was used.
- ASR: uploaded Faster-Whisper `base.en`, CPU int8, beam size 5, no VAD, no prompt carry-over. Each result was scored against the manifest reference text over the stated evaluation interval.
- RNNoise models: stock Xiph RNNoise from the supplied `pyrnnoise` native library; the experimental 95,841-parameter SSB model trained from scratch; and two stock-model post-output onset corrections.
- The onset corrections were `fast-rise` (20 ms future-gain anticipation with 0.94 gain retention) and `onset-floor` (0.32 spectral gain floor for up to 50 ms, tapered after 30 ms in 400–3,100 Hz). These are post-model corrections, not native RNNoise controls.
- Quiet attenuation is the mean RMS reduction in 20 ms frames selected from quiet portions of the clean reference. Active-level change compares processed and raw mixture RMS in speech-active frames. SI-SDR change is measured against the clean speech reference and reported relative to raw.

## Pooled WER

### No front-end filtering

| Processing | WER | Change from raw |
|---|---:|---:|
| Raw mixture | **20.05%** | — |
| Stock RNNoise | 40.71% | +20.66 pp |
| SSB-trained RNNoise | 47.70% | +27.65 pp |
| Stock + fast-rise | 44.75% | +24.70 pp |
| Stock + onset-floor | **38.54%** | +18.49 pp |

### Soft band-pass input

| Processing | WER | Change from matched raw band-pass input |
|---|---:|---:|
| Raw mixture + band-pass | **29.83%** | — |
| Stock RNNoise | 48.02% | +18.19 pp |
| SSB-trained RNNoise | 58.45% | +28.62 pp |

The soft band-pass raw baseline was 9.78 percentage points worse than the no-front-end raw baseline on this sample. The no-front-end path therefore performed better for ASR in this comparison.

## No-front-end WER by noise and SNR

| Noise | SNR | Raw | Stock | SSB-trained | Fast-rise | Onset-floor |
|---|---:|---:|---:|---:|---:|---:|
| Solar 1a | −5 dB | 13.2% | 26.9% | 32.4% | 27.2% | 28.5% |
| Solar 1a | 0 dB | 7.3% | 15.5% | 12.7% | 17.9% | 14.2% |
| Solar 2a | −5 dB | 44.6% | 59.3% | 81.3% | 60.6% | 60.6% |
| Solar 2a | 0 dB | 17.4% | 31.3% | 34.5% | 33.2% | 29.3% |
| Furnace 1 | −5 dB | 20.2% | 67.1% | 74.1% | 93.3% | 51.6% |
| Furnace 1 | 0 dB | 9.6% | 23.6% | 26.7% | 25.9% | 25.6% |
| Furnace 2a | −5 dB | 35.0% | 78.8% | 96.6% | 74.1% | 74.9% |
| Furnace 2a | 0 dB | 13.2% | 23.1% | 23.3% | 25.9% | 23.6% |

## Noise reduction and speech-level measurements

| No-front-end processing | Quiet-frame RMS reduction | Active-speech level change | SI-SDR change vs raw |
|---|---:|---:|---:|
| Stock RNNoise | 36.86 dB | −5.48 dB | +7.27 dB |
| SSB-trained RNNoise | 12.61 dB | −4.62 dB | +4.14 dB |
| Stock + fast-rise | 34.11 dB | −5.45 dB | +7.25 dB |
| Stock + onset-floor | 35.85 dB | −5.47 dB | +7.25 dB |

For the soft-band-pass path, stock RNNoise averaged 41.72 dB quiet-frame RMS reduction, −6.04 dB active-level change, and +6.55 dB SI-SDR change. The SSB-trained model averaged 23.19 dB, −5.73 dB, and +5.29 dB, respectively.

The signal metrics show that RNNoise reduced background energy and improved SI-SDR, but this did not translate into better word recognition. Speech-active level also fell by roughly 4.6–5.5 dB. WER is the primary intelligibility outcome here; noise reduction alone is not evidence of an intelligibility gain.

## Interpretation and limits

1. **Stock RNNoise was not beneficial for ASR in this test.** The large quiet-region attenuation came with substantially worse WER.
2. **The SSB-trained model did not generalize well to these mixtures.** It produced less quiet-region attenuation than stock and higher WER overall. It was a compact model trained from scratch, not a full fine-tune of the stock network.
3. **Onset corrections helped only modestly.** Onset-floor reduced stock pooled WER from 40.71% to 38.54%, but remained 18.49 points above raw. Fast-rise was worse than stock.
4. **The band-pass did not help ASR in this sample.** Its raw baseline and both RNNoise variants scored worse than their no-front-end counterparts.
5. The results are exploratory: only two speakers and two SNRs were tested. The four noise recordings were short and repeated to span each audiobook clip; they are not continuous live receiver recordings. Output loudness was not normalized before ASR. Individual clip WERs over 100% can occur when the recognizer inserts more words than the reference contains.

**Conclusion:** For these uploaded recordings, the current evidence favors leaving RNNoise off when ASR intelligibility is the criterion. Stock RNNoise can reduce noise energy, but the measured speech-recognition cost is large. Neither the trained model nor the tested onset corrections closed that gap.