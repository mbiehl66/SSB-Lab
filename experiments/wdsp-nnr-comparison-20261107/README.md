# WDSP NNR Standard/Premium vs RNNoise vs DPDFNet-2

**2026-11-07 — Experiment initiated, not a complete model ranking.** No changes to live application defaults.

## Verified resources
- [WDSP 2.11](https://github.com/TAPR/OpenHPSDR-wdsp) provides SSB Standard/Premium neural model slots and source-embedded weights; these are not RNNoise weights. Source is Windows-oriented and requires a validated standalone/integrated inference build for this Linux bench.
- [AetherSDR NNR documentation](https://docs.aethersdr.com/dsp-noise-mitigation) reports approximately 192 ms pipeline latency (depending on host chain) and warns that Premium has sometimes produced choppy audio. Do **not** blindly treat 192 ms as the measured delay of any new wrapper.
- The supplied offline `faster-whisper base.en` checkpoint and `dpdfnet2_8khz(1).onnx` can be loaded and were genuinely run on a transcript-verified smoke utterance.
- RNNoise inference is not installed in the available offline environment. The previous [RNNoise/DPDF pilot](../rnnoise-dpdf-wer-pilot-20261106/REPORT.md) did not actually measure RNNoise.

## Pilot
One *officially transcribed* LibriSpeech test-clean speaker (260), first scored utterance (29 reference words), after 10.11 seconds of unscored context, with 300–3100 Hz causal Butterworth receiver passband and recorded solar-installation noise, mixed at nominal full-clip RMS SNR:

| Condition | Unprocessed | DPDFNet-2 | WDSP Standard | WDSP Premium | RNNoise |
| --- | ---: | ---: | --- | --- | --- |
| clean | 0/29 (0.0%) | 0/29 (0.0%) | not run | not run | not run |
| solar −5 dB | 6/29 (20.69%) | 5/29 (17.24%) | not run | not run | not run |
| solar +5 dB | 2/29 (6.90%) | 2/29 (6.90%) | not run | not run | not run |

These values are **pipeline smoke-test results**, not generalizable model performance. The 29-word utterance is insufficient for model selection, confidence intervals, or superiority claims. Recorded solar audio has not been independently certified speech-free.

## Proper comparison protocol
1. Freeze source speech, noise realization, 300–3100 Hz bandpass, normalization, and a manifest of exact input WAV hashes.
2. Run **real** WDSP NNR Standard and Premium at documented defaults, no other suppression, on each 16-kHz mono input; capture audio, actual implementation version, model slot, buffer size, processing time, CPU, and measured signal delay. The WDSP library's actual NNR model rate is 16 kHz.
3. Run authentic RNNoise at 48 kHz/480 samples and genuine user-supplied DPDFNet-2 at 8 kHz, with transparent resampling and model-specific latency compensation. Do not fabricate rows for unavailable models.
4. Use official transcripts, a fixed offline ASR configuration (English `base.en`, beam 5, no VAD), and report substitution/deletion/insertion counts and micro-pooled WER **by SNR and noise type**.
5. Separate development and independent test voices, augment with genuine radio recordings and verified transcripts, and assess consonant onsets and continuity in blinded listening. Avoid optimizing exclusively on noise attenuation or one speaker.
6. Run isolated unit tests, component tests, processing integration tests and, before any app integration, actual device/latency tests.

## Deliverables & status
The current chat artifact contains a runnable standalone `benchmark.py`, six passing unit tests, manifest creation, the initial small pilot and listening FLACs. This repository branch records the experiment and observed results. **WDSP and RNNoise WER remain unmeasured**, so the app's Contest/Casual modes and model defaults remain unchanged.

External resources:
- https://github.com/TAPR/OpenHPSDR-wdsp
- https://docs.aethersdr.com/dsp-noise-mitigation
- https://github.com/xiph/rnnoise
