# SSB Speech Lab: −5 dB anomaly audit and candidate radio-denoiser comparison

Date: 7 November 2026. Status: completed mixture/ASR-record audit; WDSP NNR inference **not yet executed**.

## Verified audit findings

The preceding Radio RNN v0.4/v0.5 vs DPDF study uses `baseline/benchmark.py` and `compare_v05_wer.py` (both included in `Radio_RNN_v05_vs_DPDF_WER_20261107.zip`). The noise generation is different for Gaussian noise at every SNR because the seed explicitly includes `int(snr)*109`. The recorded solar signal is the **same 30.933375-second waveform tiled** to the longer speech clip and scaled in amplitude for different SNR levels. All signals are normalized by whole-file RMS, not by the scored interval RMS.

I reconstructed every one of the 24 baseline mixtures with the original source FLACs and the actual `Solar noise 1a.mp4`. The evaluated-interval SNR differs from its nominal input by **no more than 0.30 dB** (see `snr_realization_audit.csv`). This small discrepancy is not a plausible sole cause of the observed large WER deviations.

Radio RNN v0.5 unblended in the solar condition (three repeated scored passages, 536 reference words at each SNR):

| SNR | S | D | I | WER |
|--:|--:|--:|--:|--:|
| −10 | 492 | 15 | 301 | 150.75% |
| −5 | 422 | 12 | 402 | 155.97% |
| 0 | 189 | 9 | 111 | 57.65% |

At −5 dB the number of substitutions drops relative to −10 dB, while insertions increase from 301 to 402. Across the three voices at −5 dB, radio v0.5 produces 402 insertions; raw produces only 20 and DPDF 15. One hypothesis repeats 'we'll be back in a minute' extensively. These are recorded Whisper ASR outputs, not verified human listening errors.

## Interpretation

1. The 5-dB step need not yield a smooth WER curve on a **single realization** and only three speakers. Levenshtein word errors, especially insertion bursts, are discontinuous with small changes in the audio.
2. Gaussian draws differ across the SNR grid, which invalidates a clean within-noise-realization dose-response interpretation. This does not explain the solar example, because solar used the same tiled noise waveform.
3. Spectral enhancement artifacts and Whisper's decoding behavior are plausible causes, but the existing data cannot attribute the insertion bursts specifically to consonant damage, onset timing, or a particular neural-state instability.
4. Global RMS scaling does not materially distort SNR here; its scored-interval offsets are less than 0.3 dB. For follow-up use the same noise vector and calibration over the scored interval.

## Corrected next experiment

Freeze an independent random noise waveform (and, for recorded noise, fixed offset) for every speaker and noise family. Apply that identical underlying noise vector at −10, −7.5, −5, −2.5, 0, +2.5, +5 and +10 dB; hold the common receive passband fixed and disable upstream conventional suppressors for the direct-neural comparison. Compute WER as total substitutions+deletions+insertions divided by total reference words, per SNR and processor, using a fixed ASR model and decoding settings. Measure onset-specific word errors separately. Repeat with multiple noise realizations and new speakers, and compare at least two ASR decoding regimes before attributing isolated WER reversals to intelligibility. Validate computational latency and noise-only attenuation separately.

A tested `matched_snr.py` helper and five unit tests implement identical noise morphology across SNR levels, with exact scored-interval calibration. This helper does **not** produce neural WER results by itself.

## Candidate external radio-trained neural denoiser

TAPR OpenHPSDR-WDSP 2.11 contains actual built-in neural model data in `wdsp 2.11/Source/nnr_model_0.c`, `nnr_model_1.c`, `nnr_model_2.c`, `nnr_model_3.c`. Slots 0 and 1 are the Standard and Premium speech models; WDSP 2.11 adds CW-specific models. AetherSDR describes these WDSP NNR networks as trained on >100 real off-air HF noise recordings, with speech passed through an SSB transmit chain before mixing. It reports ~192 ms processing latency, so these are primarily Casual-mode candidates. Both need controlled WER evaluation; no relative effectiveness has been established by us yet.

Download the source and embedded weights: https://github.com/TAPR/OpenHPSDR-wdsp/archive/refs/heads/master.zip

The related RFWhisper project is *not* presently a usable radio-trained model source: its own README says neural inference is still a spectral-subtraction placeholder, despite website model-card documentation.

Sources:
- https://github.com/TAPR/OpenHPSDR-wdsp
- https://docs.aethersdr.com/dsp-noise-mitigation
- https://github.com/JakenHerman/RFWhisper
- https://github.com/Newspicel/speech-over-radio-benchmark

This report uses experimental CSVs and original mixture source code from the user's project archive. No new WDSP/DeepFilterNet model WER is claimed.