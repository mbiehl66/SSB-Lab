# DPDF speech-onset diagnostic, 6 November 2026

Four LibriSpeech speakers at −5 dB SNR were tested after 10 seconds of noise-only versus speech-containing warm-up. The true onset was measured from clean reference speech (340–480 ms after audiobook file start).

For 30 dB post-model attenuation after noise-only warm-up, median clean-correlated gain was 0.666 during onset +0–50 ms and 0.911 during +400–800 ms. Reducing the experimental cap to 15 dB yielded 0.672 at +0–50 ms: most onset attenuation was already present in the neural model, although one voice benefited.

A causal 20-ms RMS detector with 1.5 dB rise threshold triggered 30–60 ms after actual onset in the four −5 dB cases. No false alarm in these brief stationary-noise segments; generalization to real receiver noise is untested.

Two-speaker exploratory ASR (two warm-up conditions, 124 repeated word instances): cap30 generated 113 errors; a ground-truth-timed 200-ms cap15 release also generated 113 errors. Cap35 generated 120; the corresponding release generated 123. No robust WER benefit established. Oracle clean-reference timing cannot be used for live processing.

Study package: SSB_DPDF_Onset_Investigation_20261106.zip (report, scripts, acoustic/ASR tables, detector measurements, and 12 matched FLAC listening excerpts). Live application settings unchanged. The next study should test deployable VAD/look-ahead, first-word WER, and the agreed 5-percentage-point WER tolerance.
