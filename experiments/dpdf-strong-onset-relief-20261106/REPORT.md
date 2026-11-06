# SSB Lab: near-zero suppression during speech onset — exploratory study

**Date:** 6 November 2026  
**Status:** completed offline diagnostic; **not** a validated live attack controller. Original DPDFNet-2 model weights and live SSB Speech Lab settings unchanged.

## Motivation

Earlier experiments found substantial attenuation of the first speech frames after noise-only input. Reducing the experimental post-DPDF suppression ceiling from 30 to 15 dB during the first 200 ms produced little acoustic recovery. This experiment evaluates **much stronger onset relief** (0, 5 and 10 dB temporary magnitude floors or brief bypass of the original noisy signal), maintaining 30 dB suppression outside the speech-onset intervals.

The numbers are *experimental post-model STFT magnitude floors*, **not native DPDF attack-time controls**. A **0 dB floor** restores original **spectral magnitude but retains the DPDF output phase**; a **raw-audio bypass** restores the actual untreated noisy signal. Both retain uninterrupted DPDF model state updates.

## Data and processing

Eight LibriSpeech `dev-clean` speakers (3170, 3536, 3752, 3853, 2412, 2803, 3000, 3081), one scored utterance per speaker and SNR. These are reused from earlier DPDF experiments, not an independent final test set. Synthetic 250–2950 Hz band-limited speech and Gaussian noise, exactly −5 and 0 dB SNR on the scored speech. Each scored passage follows 2 s initial noise plus **10 s noise-only neural warm-up**. ONNX DPDFNet-2 at 8 kHz with measured and corrected 640-sample (40-ms at 16 kHz) model delay; Faster-Whisper `base.en`, beam 1, no ASR VAD. Correct official reference transcripts used for WER. Exactly 248 reference words per SNR.

The first four voices were explored with additional protection durations (50, 100, 200, 300 ms) and oracle 60-ms pre-roll. The subsequent four voices were evaluated on fixed key variants (200-ms 0/5/10 dB floors, 200-ms raw bypass, cap30 baseline). The **true onset is determined from clean source speech**, allowing an idealized upper-bound comparison. This is *not* available in live reception. Attack fades begin 10 ms before this oracle onset and return to cap30 over 20 ms; a deployable detector needs to account for that 10 ms advance as well.

## Results, eight speakers

| SNR | Path | Errors / 248 words | WER | Median clean-correlated first-50-ms gain | Mean onset 0–200 ms output RMS increase vs baseline |
|---|---|---:|---:|---:|---:|
| −5 dB | DPDF cap30 throughout | 197 | **79.44%** | 0.713 | 0 dB |
| −5 dB | 0 dB floor for 200 ms | 205 | 82.66% | **1.060** | +3.97 dB |
| −5 dB | 5 dB floor for 200 ms | 213 | 85.89% | 0.758 | +1.40 dB |
| −5 dB | 10 dB floor for 200 ms | 206 | 83.06% | 0.722 | +0.47 dB |
| −5 dB | raw-signal bypass for 200 ms | 202 | 81.45% | **1.046** | +4.32 dB |
| 0 dB | DPDF cap30 throughout | 142 | 57.26% | 0.765 | 0 dB |
| 0 dB | 0 dB floor for 200 ms | 138 | **55.65%** | **1.032** | +1.86 dB |
| 0 dB | 5 dB floor for 200 ms | 140 | 56.45% | 0.795 | +0.44 dB |
| 0 dB | 10 dB floor for 200 ms | 139 | 56.05% | 0.775 | +0.12 dB |
| 0 dB | raw-signal bypass for 200 ms | 145 | 58.47% | **1.026** | +2.01 dB |

**Interpretation:** A near-zero onset floor or full bypass restores considerably more clean-correlated energy to the first 50 ms than the previously tested 15 dB floor. This does **not** translate into a consistent improvement in WER. The 0 dB onset floor appears preferable to full raw bypass at 0 dB SNR, but this comparison is exploratory. A projection gain above 1 can occur due to correlation with added noise and is **not** a direct measurement of perceived consonant clarity.

### Paired speaker-cluster 95% bootstrap intervals

The intervals resample eight **speakers** (one noise realization per speaker/SNR), so are approximate and weak with small N.

| SNR | Alternative versus cap30 | Difference in WER (percentage points; positive = worse) | 95% interval |
|---|---|---:|---|
| −5 dB | 0 dB floor, 200 ms | +3.23 | [+0.40, +6.67] |
| −5 dB | raw bypass, 200 ms | +2.02 | [−0.79, +5.60] |
| 0 dB | 0 dB floor, 200 ms | −1.61 | [−6.15, +2.43] |
| 0 dB | raw bypass, 200 ms | +1.21 | [−3.54, +7.06] |

Under the project's **5 absolute percentage-point WER deterioration margin**, the −5 dB settings meet the criterion only by point estimate, not by the upper confidence bound. The 0 dB floor at 0 dB SNR meets the margin in this sample, but the data have been used in multiple exploratory analyses and therefore do not establish generalizable noninferiority.

The preceding **noise-only interval remains at unchanged cap30 attenuation**, by design. The temporary onset RMS boost above reflects a mixture of speech and noise, **not separately measured noise-only SNR**.

## Practical detector check, same original four speakers, −5 dB

A causal 20-ms RMS detector using 10-ms hops and a 1.5 dB rise above the preceding noise baseline required three consecutive positive bins. The trigger occurred 30–60 ms *after* clean speech onset. No pre-onset triggers occurred in these four short stationary-noise samples; this does not predict behavior on real fading HF channels.

| Onset strategy | Errors / 124 words | WER |
|---|---:|---:|
| Fixed cap30 | 100 | **80.65%** |
| Raw bypass for 200 ms after detection | 105 | 84.68% |
| Raw bypass with 80-ms look-ahead | 104 | 83.87% |
| 0 dB floor after detection | 107 | 86.29% |
| 0 dB floor with 80-ms look-ahead | 112 | 90.32% |

Look-ahead here simulates a **real added 80-ms output latency**, not free retrospective editing. Neither tested detector approach improved WER in this sample.

## Listening test

The accompanying offline long-speech listening collection includes approximately **65–70 seconds** per matched condition (two voices × −5/0 dB SNR). Each contains three or four separate same-speaker utterances, interspersed with two-second noise gaps. DPDF runs continuously; during each **oracle-known** utterance onset, the program tests 5 dB floor, 0 dB floor, or raw bypass for 200 ms, compared with continuous cap30 and unfiltered input. These longer examples test transitions and perceptual pumping, but **no ASR result is claimed for the long audio sequence itself**. The local page allows jumping to each of the true speech-onset positions. They protect utterance entries, **not every syllable or internal pause**.

## Conclusion and next steps

- **Acoustic finding:** going nearly to 0 dB is necessary to substantially restore first-50-ms output energy; 15 dB offers almost no improvement.
- **WER finding:** a large onset relief has not yet demonstrated a replicated recognition benefit, especially at −5 dB.
- **Detector limitation:** the existing simple threshold detector starts too late to save the earliest consonants without additional latency; 80-ms look-ahead did not solve WER on these few clips.
- **Do not deploy** a forced raw bypass or permanent 0-dB-onset rule on these data. Possible next work: a learned consonant-/onset-aware mask or fine-tuning DPDF on repeated noise-to-speech re-entries, coupled to controlled continuous-utterance testing and a predeclared 5-pp WER margin.

### Reproduction

Scripts: `run.py` (four-voice onset sweep, atomic JSON per measurement), `replicate.py` (four additional voices), `detector_experiment.py` (energy-trigger and look-ahead check), `summarize.py` (paired cluster intervals), `build_long_listening.py` (continuous-audio listening demonstration).

Tables: `observations_complete.csv` contains 120 scored reference/hypothesis comparisons; `summary.csv`, `paired_speaker_bootstrap.csv`, and `detector_wer_reconstructed.csv`. Original input audio is retrieved from the user-supplied `dev-clean.tar.gz`; DPDF model and Faster-Whisper weights are not redistributed. The test scripts use the existing `/mnt/data/ssb_onset_20261106/onset_probe.py` as their reference implementation.