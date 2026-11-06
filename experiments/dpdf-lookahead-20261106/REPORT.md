# DPDFNet-2 causal speech-onset preview pilot (6 November 2026)

**Status:** Completed exploratory experiment; **not a validated live DSP change**. All recordings and complete executed scripts are in the conversation artifact `SSB_DPDF_LookAhead_Pilot_20261106.zip` (17 MB). [Raw ASR observations](observations.csv) · [Results summary](summary.csv) · [Cluster bootstrap](paired_bootstrap.csv).

## Objective and methodology

Test whether buffering **60, 100 or 150 ms** of input audio allows a detector to identify speech after noise and temporarily protect the *earlier* speech frames. DPDFNet-2 uses the supplied real 8-kHz ONNX model, resampled to 16 kHz and aligned for its approximately 40-ms neural delay. Its **steady-state experimental post-model STFT suppression ceiling remains 30 dB** in every condition. At each detected onset, only a **200-ms window** is relaxed to a **0 dB magnitude floor** (retaining neural phase); there are 10-ms attack/release fades. The audio is **not** globally mixed wet/dry.

Four known LibriSpeech dev-clean speakers (3170, 3536, 3752, 3853) at **−5 and 0 dB SNR**, with 250–2950 Hz once-bandlimited Gaussian noise and speech. For each case: 12-second noise-only preamble; first scored utterance; 1-second noise-only gap; **second presentation of the same scored utterance**. Thus WER per SNR covers 248 *repeated* word instances (124 unique reference words). Only **four distinct speakers**; repetitions are not independent. Offline Faster-Whisper `base.en` scores the two passages separately using fixed decoding. Whole-utterance WER and approximately first-five-word errors are recorded. Clean speech onsets are used **only for evaluation**, never to trigger the causal detector.

### Timing correction

An earlier energy detector took three successive 20-ms RMS windows at 10-ms hops but backdated the reported trigger to the start of the first window. That was **40 ms before the decision became causally available**. In this study the trigger time is the **end of the third window**. The actual trigger was typically **60–100 ms late** relative to clean onset. The preview allows returning to the **original buffered samples** at decision time minus 60/100/150 ms; this entails extra Casual-mode playback latency. Preview window lengths differ while the 200-ms suppression-relief duration is fixed.

The initially predeclared detector required 300 ms of noise below the baseline +0.35-dB hysteresis before it could re-arm. This was too strict: it usually detected **the first**, but missed **the second**, speech entry. A **post-hoc exploratory sensitivity check** changed that rearm threshold to +0.8 dB, with the same 300-ms hold. It detected both entries but also produced extra triggers within continuous speech. This is **not independent validation**.

## Main results: revised re-arm sensitivity (+0.8 dB)

| Input SNR | Steady DPDF 30 dB | Preview 60 ms | Preview 100 ms | Preview 150 ms |
|---:|---:|---:|---:|---:|
| −5 dB | **82.26%** (204/248) | 88.71% (220/248) | 85.08% (211/248) | **81.85%** (203/248) |
| 0 dB | 52.42% (130/248) | **46.77%** (116/248) | 49.19% (122/248) | 50.81% (126/248) |

The pre-agreed *maximum acceptable* WER deterioration is **5 absolute percentage points**, not relative percent. At −5 dB: 60-ms preview worsened observed WER by **+6.45 pp** (fails), 100 ms by **+2.82 pp**, 150 ms by **−0.40 pp**. Their exploratory four-speaker bootstrap upper limits nonetheless **all exceed +5 pp**; no setting has convincingly satisfied a formal non-inferiority test at weak SNR. At 0 dB, 60 ms improved observed WER by **−5.65 pp**, but this is a small post-hoc detector sample rather than robust evidence for production.

**First-five-word ASR edit errors** (including insertions) for eight repeated passages:
- At −5 dB: baseline 33, preview 60 ms 48, 100 ms 41, 150 ms 38.
- At 0 dB: baseline 24, preview 60 ms 16, 100 ms 21, 150 ms 24.

In the first 50 ms at −5 dB, mean clean-correlated gain rose from **0.65** (baseline) to **1.03** (60 ms) and **1.11** (100/150 ms). This proves better **energy preservation**, **not** better consonant recognition.

### Pre-onset noise reopening

Compared with uninterrupted suppression, the mean RMS level in the 100 ms *before* clean-reference onset increased by:
- At −5 dB: **0.0 / 19.0 / 28.0 dB** for 60/100/150-ms previews.
- At 0 dB: **0.0 / 22.9 / 27.9 dB** respectively.

The prior-100-ms region may include weak clean speech missed by the clean-derived onset marker, so the metric is not entirely guaranteed to be noise-only. Nevertheless, it demonstrates the risk of **audible hiss bursts before detected speech**, especially for 100–150 ms. The preceding steady noise preamble retains about **29 dB suppression** in every method.

## Original strict-rearm sensitivity (+0.35 dB, misses second onset)

| SNR | Baseline | 60 ms | 100 ms | 150 ms |
|---:|---:|---:|---:|---:|
| −5 dB | 82.26% | 82.66% | 86.69% | 85.08% |
| 0 dB | 52.42% | 50.81% | 49.19% | 50.40% |

The discrepancy between detector settings is a central negative finding: **onset timing alone is insufficient without reliable re-arming and accurate speech detection**. At −5 dB, even oracle-timed 0 dB protection in this tiny sample did not improve the overall WER. A separate 100-ms raw-waveform bypass after strict-detector triggering also failed to show a dependable advantage.

## Longer listening examples

The companion ZIP has `long_listening/index.html`, with four **66–71-second** conditions (two speakers × −5/0 dB), using **three or four distinct utterances**, with 2-second speech-free gaps. Each offers matching raw, baseline cap30, and 60/100/150-ms preview FLAC tracks; same amplitude, no gain normalization. A jump button navigates to each clean-derived onset. These longer clips are **not** the repeated-utterance WER-scored dataset. Their detector frequently retriggers within ongoing speech, which listeners should evaluate for audible pumping. The source manifest includes every detector trigger and actual onset.

## Conclusion and limitations

**Preview buffering works acoustically but does not yet improve WER reliably at −5 dB.** Faster re-arming protects additional speech entries but increases recurring suppression transitions; longer preview often opens noise early. Do not modify live settings. If continuing, evaluate the project's existing radio-trained speech-onset/VAD detector for **early unvoiced consonants**, causal decision delay, precision, and noise-burst false triggers. Revalidate on new speakers/noise seeds and keep the **5-pp maximum WER deterioration** and low-latency Contest bypass. These 60–150-ms previews add output delay and require Casual-mode latency accounting.

Five component/integrity tests passed. Full source, transcript-level records, 20 lossless listening tracks, and SHA-256 manifest are in the exported ZIP. No neural retraining, model-weight changes, or live application modifications were made.
