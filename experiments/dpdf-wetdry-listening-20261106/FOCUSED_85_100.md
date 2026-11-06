# Focused wet/dry comparison: 85–100% wet (6 November 2026)

This variant implements the listener's observation that a **90–95% wet blend** best restores the consonants suppressed by DPDFNet-2 at −5 dB SNR, with **85%** and **100%** as adjacent controls.

- Slider range **85–100% wet**, adjustable in **1-percentage-point increments**
- One-click presets **85%, 90%, 95%, 100%**
- Default **92% wet**
- Same six listening cases (2 speakers × −5, 0, +5 dB), 52 recordings and 15/20/25/30/35 dB post-model attenuation ceilings
- Original, unprocessed *noisy* audio is dry. Mixture at sample n: `wet_fraction × processed[n] + (1 − wet_fraction) × original_noisy[n]`
- Original 16 kHz mono PCM16 audio packs are **byte-for-byte identical** to the previous wet/dry listening package; no reprocessing or normalization was applied.

The updated offline package is `SSB_DPDF_WetDry_Focused_85_100_20261106.zip`, provided as a conversation artifact. The corresponding HTML source is [index_focused_85_100_template.html](index_focused_85_100_template.html). Rebuild via the existing [build_wetdry.py](build_wetdry.py), supplying this focused template with `--template`.

**Verification:** all six packed audio files have matching SHA-256 hashes compared with the previous player; offline Chromium playback checks passed for 85%, 90%, 95%, 100%, and 92% while playing, including method and speaker/SNR switches.

This is a *listening* comparison only. WER for blended outputs remains **unmeasured**, and the accepted maximum **3 absolute percentage-point WER deterioration** is unchanged. No production defaults were altered.
