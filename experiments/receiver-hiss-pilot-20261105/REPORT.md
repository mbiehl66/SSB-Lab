# SSB Speech Lab — real receiver hiss pilot (5 November 2026)

**Status:** Measured exploratory ASR pilot, not a production preset. The supplied ~90 s MOV contains 26 s of candidate receiver hiss from 2–28 s, ~33 s of actual speech plus hiss, and a second 19 s candidate of receiver hiss from 68–87 s. We used **only the first hiss interval** for the controlled WER pilot. Because manual listening approval is outstanding, it remains *candidate* speech-free receiver noise. All noise samples are from one recording and not independent receiver sessions.

## Protocol

Five previously unused **LibriSpeech dev-clean** speakers (652, 1272, 1919, 1993, 2428), one selected target passage and same-speaker 10 s warm-up each. Original reference transcripts were used; clean-reference Whisper WER = 2/133 = 1.50%. A 250–2850 Hz fourth-order zero-phase SSB bandpass was applied *once* to clean speech; the captured receiver noise was not re-filtered. Input sequences contained 2 s of noise-only, 10 s of warm-up speech mixed with noise, followed by 8–11 s scored target speech. The 26 s continuous recorded noise interval was **not looped**. Its level was scaled to exact scored-region SNR −5, 0 or +5 dB, without extra receiver bandpass or blanker. Samples were matched within each speaker/SNR condition with a common anticlip gain.

Original 8 kHz DPDFNet-2 checkpoint, corrected 640-sample/40-ms delay at 16 kHz, experimental 20 dB post-model magnitude floor. Offline prototype conventional sequence: Wiener → time-frequency mask → spectral suppression. Tested paths: unfiltered, CF 0/10/45, CF 5/30/65, direct DPDF /20 and CF 0/10/45 → DPDF /20. Offline Faster-Whisper base.en (beam 1, deterministic, no VAD during scored evaluation), normalized word-level Levenshtein distance against exact LibriSpeech transcripts. All 75 ASR hypotheses are preserved in `pilot_all_observations.csv`. **No additional receiver front-end** is applied.

## Pooled WER (%; 133 reference words per SNR, five speakers)

| Input SNR | Unfiltered | CF 0/10/45 only | CF 5/30/65 only | Direct DPDF /20 | CF 0/10/45→DPDF /20 |
|---:|---:|---:|---:|---:|---:|
| −5 dB | 75.94 | 72.18 | 70.68 | **62.41** | 69.92 |
| 0 dB | 42.11 | 45.11 | 45.86 | **35.34** | 42.11 |
| +5 dB | 26.32 | 33.08 | 30.08 | **25.56** | 30.08 |

WER over 100% is possible (no values over 100% in this particular pooled table). The experimental direct DPDF ceiling is **not** equivalent to a native UI slider or a trained model's internal gain ceiling.

## Paired speaker-cluster uncertainty, hybrid minus direct DPDF

| SNR | Difference in WER (percentage points) | Exploratory 95% bootstrap interval |
|---:|---:|---:|
| −5 | +7.52 | [−3.91,+18.12] |
| 0 | +6.77 | [−4.32,+18.90] |
| +5 | +4.51 | [−2.29,+10.29] |

Positive values mean **more errors** with CF before DPDF. All intervals include zero. Only five speaker clusters were available; these intervals are exploratory and should not be interpreted as strong significance evidence.

## Noise-only attenuation

The CF-only 0/10/45 setting reduced the initial 2-second noise-only RMS by approximately 2.42 dB. Direct DPDF /20 reduced it by approximately 20.17–20.43 dB; CF 0/10/45 followed by DPDF /20 reduced it by approximately 22.94–22.99 dB. This is noise-only attenuation, *not* an output speech-present SNR improvement and does not establish sound comfort.

## Interpretation and limits

Direct DPDF gave lower pooled WER than both CF-alone and CF→DPDF at each SNR tested. The added low-mask CF stage increased attenuation by ~2.5–2.8 dB but also increased WER by 4.5–7.5 percentage points relative to direct DPDF in this small pilot. The same general pattern appeared in earlier synthetic-hiss replication; it is **not yet a deployment decision**. This pilot used one noise recording, only five narrators, and <12 s scored audio per narrator. No listener ratings are available for watery artifacts or subjective fatigue. We have not verified faint-signal absence by ear, and have not run the second candidate noise clip as an independent condition. The **actual radio speech** in the MOV has no verified transcription; its diagnostic ASR outputs cannot be treated as WER.

## Files

`pilot_all_observations.csv` (75 scored utterance/path rows and ASR hypotheses), `pilot_summary.csv`, `pilot_clean_reference.csv`, `paired_bootstrap.csv` and the exact Python script `pilot_real_noise.py` preserve the data and processing definitions. The project audio ZIP contains the noise and actual-radio-speech listening samples. Rebuild requires the project-provided `dev-clean.tar.gz`, DPDF ONNX, and offline Whisper model.