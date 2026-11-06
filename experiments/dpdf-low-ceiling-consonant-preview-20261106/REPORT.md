# DPDF low-ceiling consonant-preview pilot — 6 November 2026

**Exploratory offline diagnostic. No live application changes.**

## Question

The listener established that at low SNR a 30 dB experimental post-model suppression ceiling is too aggressive and muffles speech. Short 30→0 dB onset transitions created audible hiss windows and only affected entries after substantial pauses, missing consonant-scale transitions within speech. Can a substantially lower baseline (15 dB at −5 dB input SNR, 20 dB at 0 dB), combined with 80 ms of modest relief on sharply detected spectral changes, improve ASR intelligibility without producing the earlier noise pumping?

## Signal path

- Four dev-clean voices (3170, 3536, 3752, 3853) and synthetic 250–2950 Hz once-band-limited Gaussian noise at measured −5 and 0 dB SNR; no receiver front-end is reapplied. Each scored utterance appears twice, separated by one second of noise. Total four speakers × two SNRs × two presentations × four methods = **64 ASR observations**, representing 124 **unique** reference words repeated twice per SNR (248 scored word instances/SNR).
- DPDFNet-2 genuine 8 kHz ONNX model aligned for 40 ms delay; experimental 16 kHz post-model STFT magnitude floor. The recurrent model state is not reset or sped up.
- Steady floor **15 dB at −5 dB SNR**, **20 dB at 0 dB SNR**. The same DPDF output is modified, for at most **80 ms**, by a small spectral floor reduction to **10 dB** or **5 dB**, with 7 ms local fades. The original untreated audio is included for reference. No 30→0 dB transitions.
- On the **raw** receiver-like input, compute 20 ms STFT windows with 5 ms hops, in 1400–2900 Hz. Positive spectral novelty must exceed the 99.5th percentile of 10 seconds of noise-only calibration. A future 80 ms sequence of 20-ms RMS windows must show at least **+1 dB** speech-like rise relative to median calibration noise. Consecutive alarms have a 70 ms minimum separation **without a silence/re-arm prerequisite**. Noise-only calibration thresholds are estimated within each mixture; results are not fully independent false-alarm validation.
- Temporal causality: the spectral event uses samples through its center +10 ms, and the future RMS windows through approximately event +100 ms. The relief begins event −20 ms, so a real implementation needs **120 ms of preview/output buffering**, not 100 ms. This pilot generates offline buffers; it is *not* verified as live streaming implementation.
- Clean speech is used solely for scored reference and a rough detector-on-speech metric. No forced phoneme alignment or manually labeled /s/ or /t/ boundaries were available, so event labels are **spectral transitions**, not certified consonants.

## Short repeated-passage WER

| SNR | Unfiltered | Low steady ceiling | 80-ms relief to 10 dB | 80-ms relief to 5 dB |
|---:|---:|---:|---:|---:|
| −5 dB, steady 15 | 113.71% (282/248) | **87.50% (217/248)** | 93.55% (232/248) | 86.69% (215/248) |
| 0 dB, steady 20 | 64.11% (159/248) | 50.00% (124/248) | **45.16% (112/248)** | 47.18% (117/248) |

A fixed **five-percentage-point WER indifference margin** applies for noise-reduction selection. At −5 dB the 10-dB relief **fails** by point estimate (+6.05 pp). The 5-dB relief changes WER −0.81 pp, but its four-speaker bootstrap 95% interval spans approximately −11.67 to +10.66 pp. At 0 dB the 10-dB relief improves observed WER −4.84 pp, but the interval includes zero [−10.77, +1.70 pp]. No robust advantage is established.

**First-five-reference-word errors:** at −5 dB, steady 15 dB has **36**, both transient variants **44**; at 0 dB, steady 20 dB has **25**, either transient variant **22**. Thus first-consonant/first-word protection is **not demonstrated** at the weakest SNR.

Detector diagnostics across the eight initial mixtures: in eight 10-second calibration gaps there were **two** post-2-second triggers combined. The 80-ms relief affected about 2.7–10.8% of the post-preamble window at −5 dB, and 7.2–26.3% at 0 dB, varying substantially by speaker. These measured trigger rates are not estimates of precision for /s/ or /t/, and high activity could cause audible modulation.

## Longer passages, distinct text

Two of the previously tested speakers were used to create approximately 66–71-second continuous listening sequences with **three or four distinct spoken passages** and 2-second gaps. These sequences were also scored with the official LibriSpeech transcripts: **56 additional ASR observations** (two speakers × two SNRs × seven distinct passages per SNR × four methods, i.e. seven utterances for each SNR). They involve **311 distinct reference words/SNR**, but only two speakers also included in the initial pilot.

| SNR | Unfiltered WER | Low steady baseline | 10 dB transient | 5 dB transient |
|---:|---:|---:|---:|---:|
| −5 dB, steady 15 | 96.14% | 93.57% | **89.07%** | 91.96% |
| 0 dB, steady 20 | 92.60% | **71.38%** | 78.14% | 78.78% |

**Important reversal:** In these distinct sentences, the 10-dB relief appears beneficial at −5 dB (−4.50 pp) but both transient variants worsen WER at 0 dB (+6.75 and +7.40 pp), exceeding the 5 pp criterion. Some passages contain severe recognition errors; do not choose presets by pooling these non-independent observations as though they were a fresh speaker holdout.

## Interpretation

1. User-selected lower steady-state suppression remains the sensible test baseline for weak SSB signals. There is no justification for returning to 30 dB steady suppression at −5 dB.
2. Shorter, smaller transient relief avoids the conceptual design flaw of 30→0 dB noise windows and can detect spectral changes in the middle of speech without long silent gaps.
3. **The detector is not a validated consonant detector.** Spectral flux identifies rapid changes; noise and non-consonant speech also produce them. The model can erase a weak consonant before post-model relief, and first-word errors at −5 dB remain problematic.
4. The advantage **does not generalize across these two test protocols**. No production onset modifier should be enabled. The next informative test would require annotated within-speech phoneme timestamps and a detector optimized for high precision on weak /s/ and /t/, ideally with speaker-disjoint confirmation and real streaming latency measurement.
5. These comparisons test experimental post-DPDF magnitude floors, *not* changing native DPDF model weights or its recurrent-state attack constant. Audio measured on offline buffered mixtures. The 5 pp indifference criterion is an engineering tolerance, not statistical equivalence.

## Reproduction and listening

- `run_consonant.py` contains the causal spectral novelty detector, 120-ms preview accounting, floor processing, and short utterance WER protocol.
- `test_pilot.py`: four component tests, all passed.
- `observations.csv`: all 64 short-passage ASR hypotheses and reference transcripts; `summary.csv` pooled results; `speaker_bootstrap.csv` exploratory four-speaker bootstrap intervals; `detector_diagnostics.json` exact trigger times.
- `make_long.py` generates distinct-utterance longer recordings; `long_wer.csv` contains all 56 corresponding scored observations.
- `long_listening/index.html` opens a local offline listening player switching between original, low steady suppression, short 10-dB and short 5-dB relief. All variants retain matched original amplitude; no loudness normalization.

The LibriSpeech corpus, actual DPDFNet-2 checkpoint, and offline Faster-Whisper model are external inputs supplied separately in the project and **are not redistributed** with this package. No application defaults were changed.