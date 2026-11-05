# Methodological erratum — regular HF radio noise WER experiment (2026-11-05)

**Status: previous WER interpretations withdrawn for the intended regular-radio-noise task.**

After inspecting the 2026-11-05 offline listening samples, the user reported a clearly audible second operator, at times louder than the LibriSpeech target speaker. Inspection of `run_regular_radio.py` confirms that its `load_noise()` function extracted the first 7.5 seconds from `HAM 40m French radio 2021-11-28 7105.0kHz.wav by klankbeeld.mp3`, then repeated that segment (including time reversals). The experiment did not independently establish that the selected segment was speech-free; the initial report itself noted this limitation.

A second voice in the input changes the task into co-channel speaker separation. Whisper may output words belonging to the interference source, so its WER against the LibriSpeech target transcript is not a valid basis for choosing a **background hiss/noise suppression** configuration. Consequently, previously published numerical WER values in `results.csv`, `validation.csv`, `summary.csv`, the earlier listening page, and `REPORT.md` are **historical records only**, not validated measurements of ordinary noise suppression. Do **not** reuse SNR-dependent filter recommendations derived from them.

This invalidation is about **experimental construct validity**, not a claim that the underlying CSV values were fabricated or numerically miscomputed. The values may accurately represent performance on the wrong signal-separation task. The 7.5-second segment was also repeated to make longer clips, which is an additional mismatch to natural radio noise.

A replacement listening CONTROL has been created using the same target voice with only explicitly generated SSB-bandlimited Gaussian noise, at −10 through +10 dB, and with mathematically verified noise-only construction. That control is not itself a completed DPDF/ASR benchmark: neural processing and WER must be recomputed using the corrected mixtures before any new recommendation.

After establishing model performance on controlled hiss, real field-noise recordings should be selected by direct listening and independently screened to ensure there are no operators, voice harmonics, other signals, or spoken content in the measured background.