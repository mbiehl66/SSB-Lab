# SSB Speech Lab: relative 5 dB consonant-onset suppression relief

**Date:** 6 November 2026. **Status:** executed exploratory comparison; **no production settings changed**.

## Research question

The user reported that large jumps in DPDF post-model attenuation produce audible bursts of hiss and often fail to help within-word consonants. This pilot tests a **relative 5 dB decrease** from each SNR-dependent steady-state suppression ceiling, keeping the previously evaluated detector and timing fixed. It is not a change to the neural model's internal attack dynamics.

At −5 dB input SNR, use 15 dB steady attenuation ceiling and 10 dB during detected events; at 0 dB input SNR, use 20 dB steady and 15 dB during events. Compare with steady-only processing and the previous **10 dB relative** decrease (15→5 or 20→10). All caps are **experimental post-DPDF STFT magnitude floors**, not the native model's controls.

## Fixed signal processing

- Genuine DPDFNet-2 8 kHz ONNX model, 16 kHz input/output conversion and established **40 ms model alignment**.
- Exactly the same 20 ms STFT/5 ms hop high-frequency spectral-flux detector (1.4–2.9 kHz), 99.5% noise calibration percentile, future 80 ms RMS-rise criterion (+1 dB), 70 ms refractory interval, as in the immediately preceding pilot. **120 ms preview** accounts for availability of the look-ahead decisions.
- At each detection, protect an **80 ms event window** starting 20 ms before the spectral event, with **7 ms fades**. This does **not** require a long silent interval to rearm.
- *Only the temporary ceiling changed.* No wet/dry mixing, additional front-end bandpass, model reset, or accelerated recurrent updates.
- Same once-band-limited single-speaker synthetic Gaussian-noise mixtures as the immediately preceding experiment (250–2950 Hz) and the same offline Faster-Whisper `base.en` with fixed settings.
- The 5 pp WER indifference margin is a design threshold, not statistical equivalence. No case here is a fresh speaker-disjoint holdout because all speakers were previously examined.

## Short repeated-passage experiment (4 speakers)

Each SNR is **248 scored word instances** comprising 124 unique reference words repeated twice. The previous baseline and 10 dB relative experiment were re-used from their saved ASR transcripts, on identical noise and input samples. The **20→15 dB** results at 0 dB SNR are newly computed. All 48 observations were audited against the reference/hypothesis word edit distance.

| Input SNR | Steady | Relative −5 dB | Relative −10 dB |
|---|---:|---:|---:|
| −5 dB (15 dB normal ceiling) | **87.50% WER** (217/248) | 93.55% (232/248) | 86.69% (215/248) |
| 0 dB (20 dB normal ceiling) | 50.00% (124/248) | **49.19%** (122/248) | 45.16% (112/248) |

Paired 5 dB versus steady differences: **+6.05 pp** at −5 dB (fails observed 5 pp criterion; four-speaker exploratory bootstrap interval +2.31 to +10.17); **−0.81 pp** at 0 dB (interval −3.60 to +2.03). The first-five-word edit errors were **36 steady vs 44** for either relief setting at −5 dB, and **25 steady vs 23** for relative −5 dB at 0 dB. Thus the weak-signal first-word benefit is **not** demonstrated.

## Long distinct-passage check (2 speakers)

Four recordings lasting **65.94 and 71.28 seconds** (two speakers × two SNRs), containing 3–4 distinct text passages each, and seven passages / **311 unique reference words per SNR**. Baseline and existing 10 dB relative methods were verified against the previous saved audio to within one 16-bit PCM quantization step. The 20→15 dB processing was newly generated and scored on all seven passages. At −5 dB the 15→10 dB scores are reused from the identical previous experiment.

| Input SNR | Steady | Relative −5 dB | Relative −10 dB |
|---|---:|---:|---:|
| −5 dB (15 dB steady) | 93.57% WER (291/311) | **89.07%** (277/311) | 91.96% (286/311) |
| 0 dB (20 dB steady) | **71.38%** (222/311) | 72.03% (224/311) | 78.14% (243/311) |

The smaller 5 dB relative reduction is **better than the 10 dB change** on the two-speaker long-passage test, particularly at 0 dB. It remains within the **observed** 5 pp WER tolerance relative to steady suppression in both long-passage cases. However, the short repeated-passage experiment has the *opposite result at −5 dB*, indicating substantial sensitivity to speech content, detector triggers, and sample size. The two-speaker long result cannot establish generalization; its bootstrap intervals are not inferentially trustworthy.

## How much does the smaller change affect acoustic level?

For the 66–71-second samples, RMS *within detected event windows* increased relative to steady-only processing by:

| Speaker | SNR | Relative 5 dB relief | Relative 10 dB relief |
|---|---:|---:|---:|
| 3170 | −5 dB | +0.43 dB | +1.60 dB |
| 3536 | −5 dB | +0.22 dB | +0.93 dB |
| 3170 | 0 dB | +0.04 dB | +0.19 dB |
| 3536 | 0 dB | +0.02 dB | +0.09 dB |

These are **output-level differences during all flagged events**, which include speech as well as noise. They are **not a measurement of hiss alone or subjective pumping**. The comparison nevertheless confirms that the relative 5 dB modification creates smaller amplitude changes than the 10 dB modification at the same detected events. In these long recordings, 24–57 detector triggers occurred per 66–71 seconds. No claim of accurate /s/ or /t/ labeling can be made; the detector only identifies broadband/spectral novelty.

## Interpretation and next experimental gate

1. The user-defined **15 dB steady floor at −5 dB input SNR and 20 dB at 0 dB** should be retained for this experimental comparison, not replaced with 30 dB steady suppression.
2. A **5 dB relative** rather than absolute event reduction addresses the intended design and produces smoother-level transients than a 10 dB relative step. That is an acoustic result; listener confirmation of reduced pumping is still needed.
3. Under the previous 5 pp rule, this modification **does not pass the short −5 dB comparison** (+6.05 pp observed deterioration), whereas it passes the long −5 dB and both 0 dB comparisons *by point estimate*. A production preset cannot be selected from these inconsistent, reused samples.
4. Test on substantially more **speaker-disjoint** utterances with phoneme-annotated /s/ and /t/ locations, separately reporting in-word consonant recall and whole-utterance WER; preserve speaker-cluster dependence. Compare the current detector against more phoneme-specific detection before enabling it live.
5. The preview still implies roughly **120 ms extra Casual-mode buffering**, not appropriate for Contest mode without additional latency justification. No native DPDF attack parameter was changed.

## Reproduction and files

- `pilot_relative5.py` regenerates short conditions using the previous benchmark and only newly transcribes the 20→15 dB case.
- `long_relative5.py` processes four longer mixtures and transcribes the new condition, using the earlier package to verify unchanged baseline audio.
- `analyze.py` recomputes pooled WER and exploratory speaker-cluster confidence intervals.
- `test_results.py` audits all ASR edit distances, unique record keys, 16 lossless FLAC files, and matched prior values.
- `summary.csv`, `paired_bootstrap.csv`, `pilot_results/results.csv`, `long_results.csv`, `long_listening/manifest.json`, and `long_listening/audio/*.flac` are included.
- `long_listening/index.html` is an offline matched A/B listener with playback-position preservation and jump-to-utterance buttons. All audio retains original matched levels, is 16 kHz mono PCM16 FLAC, and is not loudness-normalized.
- Runtime dependencies: the supplied 8 kHz DPDF ONNX checkpoint, offline Faster-Whisper base.en model and original `dev-clean.tar.gz`, plus the earlier experiment’s `run_consonant.py` and `run_pilot.py`. These large model/corpus assets are not redistributed.

**No production changes were made.**