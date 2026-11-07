# SSB Speech Lab — RNNoise versus DPDFNet-2, paired WER pilot

**Date:** 2026-11-06 / 2026-11-07 UTC. **Status: partially completed benchmark.**

## Main finding and important non-result

The original project asked for a matched RNNoise/DPDFNet-2 WER comparison and to examine the feasibility of modifying RNNoise attack to protect consonants. Genuine DPDFNet-2 and unprocessed baselines were measured on exactly identical mixtures. **RNNoise was NOT measured** because the supplied offline files and Linux runtime lack `pyrnnoise`/RNNoise trained weights; installation and remote package retrieval were unavailable in the runtime. The Python `rnnoise_process` code has only been validated using a **mock delayed-identity backend**, not the real RNNoise library. No RNNoise-versus-DPDF ranking is possible. This status is essential when reading the numeric results.

## Method

* Original clean audio: 3 disjoint LibriSpeech test-clean 75–90 s examples from user-supplied `SSB_LibriSpeech_FLAC_part_04.zip`: `test_260_123286_0000`, `test_3729_6852_0000`, `test_7127_75946_0001`.
* Official reference and scored passage boundaries from archive `manifest.csv`; model processing of the **entire audio including lead-in warm-up**, then ASR of `eval_start_s` to EOF.
* Receiver passband once at 8 kHz: fifth-order Butterworth bandpass, 300–3100 Hz, causal SOS; **no conventional Wiener, time-frequency mask, spectral noise suppressor, blanker, AGC, noise gate, or raw-audio wet/dry mixing**.
* Deterministic Gaussian noise, plus a separate **recorded solar installation noise** from `Solar noise 1a.mp4`; both bandlimited to 300–3100 Hz. Per-full-recording RMS SNR −10, −5, 0, +5 dB; nominal RMS SNR is not speech-active SNR. The recorded solar sample **has not been validated completely speech-free**; its composition and time-varying spectrum may affect accuracy. It may also contain bursts, nonstationary noise, or receiver audio. The recording was repeated as needed to match duration. These are controlled mixtures, **not genuine on-air speech reception**.
* Fixed seed 20261106; no per-condition tuning; exact same mixture for all engines.
* Genuine user-supplied `dpdfnet2_8khz(1).onnx` run through `dpdfnet.StreamEnhancer` at native 8kHz, unrestricted normal model output, no custom post-model attenuation ceilings. Measured ~50 ms total streaming alignment offset (including 10 ms initial startup slot) corrected in the analysis; separate waveform cross-correlation check reported zero residual shift.
* `faster-whisper 1.2.1`, user-supplied local `base.en` checkpoint, `beam_size=5`, `temperature=0`, English, no Whisper VAD, no prompt carryover. WAV decoded from 8 kHz model output to 16 kHz for recognizer. The same fixed decoding was used for all conditions.
* Reference punctuation stripped and text normalized consistently. WER = (word substitutions + deletions + insertions)/reference word count, **micro-pooled** per condition. There are 536 reference words (188+197+151) per condition across three independent voices; 54 total ASR observations (2 engines × 27 cases: clean + 2 noise types × 4 SNR levels per speaker).

## Observed pooled WER

| Noise | SNR (dB) | Raw WER | DPDF WER | WER change (DPDF − raw) | RNNoise |
|---|---:|---:|---:|---:|---|
| Gaussian | −10 | 111.57% | 91.79% | −19.78 pp | Not measured |
| Gaussian | −5 | 102.80% | 68.66% | −34.14 pp | Not measured |
| Gaussian | 0 | 48.69% | 45.34% | −3.36 pp | Not measured |
| Gaussian | +5 | 26.49% | 38.43% | +11.94 pp | Not measured |
| Recorded solar | −10 | 112.87% | 49.44% | −63.43 pp | Not measured |
| Recorded solar | −5 | 47.76% | 23.32% | −24.44 pp | Not measured |
| Recorded solar | 0 | 21.46% | 11.94% | −9.51 pp | Not measured |
| Recorded solar | +5 | 11.19% | 5.04% | −6.16 pp | Not measured |
| Clean 300–3100 Hz | N/A | 3.92% | 4.10% | +0.19 pp | Not measured |

WER >100% is possible due to hallucinated insertions. No confidence interval or significance claim is appropriate for just three independent speakers and one fixed noise realization per type/SNR/speaker.

### Why +5 dB Gaussian looks unusually bad for DPDF

At +5 dB Gaussian, DPDF has 98 substitutions, 8 deletions, **100 insertions** across three passages, versus raw 119 substitutions, 7 deletions, **16 insertions**. One speaker (`test_7127_75946_0001`) produced repeated Whisper insertions near the tail of DPDF-enhanced speech, with the phrase "We'll rethink this" repeated many times. That makes DPDF WER 75.5% for this sample despite lower substitution counts on the same words. This is a real failure of the fixed *enhancement-to-ASR* chain, but it **does not prove that the acoustic content of 75% of words was deleted**. Per-clip complete reference and hypothesis are preserved in `results/per_clip_wer.csv` rather than silently filtering hallucinated predictions.

## RNNoise attack/source-code finding

Official `xiph/rnnoise/src/denoise.c`, within `rnnoise_process_frame`, calculates predicted band gains every 10 ms and applies:

```c
float alpha = .6f;
g[i] = MAX16(g[i], alpha*st->lastg[i]);
```

This caps the rate at which gain **falls** (suppression **increases**) from one frame to the next, helping avoid abrupt attenuation. It is **not an upward-gain attack control**; if RNNoise predicts a high speech gain, the code does not delay its rise with this expression. Changing `.6f` is possible in a rebuilt native RNNoise library, but it tunes the *onset of attenuation / gain decay*, and it does not guarantee recovery of consonants lost because the network predicts low speech gain. The stock `pyrnnoise` Python API has no exposed attack parameter.

For a meaningful consonant-onset experiment, implement a **conditional gain floor or explicit gain-rise policy** on selected frequency bands within RNNoise's native gain stage, triggered by a validated causal speech-onset indicator. Avoid passing raw signal through by unrestricted wet/dry mixing. Evaluate several settings versus *unmodified RNNoise* on development speakers; choose one setting; validate on disjoint voices, independent noise clips and actual on-air receiver recordings. Primary endpoint WER, with substitution/deletion/insertion counts and first-word accuracy. Track noise residual and speech-continuity/false-trigger effects. A naive floor applied all the time can reduce noise attenuation and worsen listening comfort; the specific mechanism remains **unvalidated**.

## Existing SSB project evidence (not directly comparable numerically)

The earlier `dpdf-ceiling-tradeoff-20261106` experiment used different speakers, bandpass and post-model attenuation ceilings. It found that CF→DPDF apparent WER gains did not generalize in independent validation; keeping conventional noise reduction bypassed was the appropriate reference here. The preceding `dpdf-onset-recovery-20261106` experiments found that replaying frames or resetting recurrent state at oracle speech onsets **worsened** WER, not a validated DPDF attack adjustment. Neither prior WER table can be pooled with this one as if recording conditions were identical.

## Replication and next gate

See `README.md` for commands and requirements. The code detects when `pyrnnoise` is missing and **never substitutes** other models; once authentic `pyrnnoise` is available, it automatically processes the same recordings and adds the `rnnoise` condition. The original FLAC and solar file, ASR weights, and ONNX checkpoint are intentionally excluded from the results archive (they are already among the project uploads). Unit tests test word edits, SNR construction, DPDF output length, and RNNoise 48kHz framing/time alignment using a mock backend. **RNNoise inference tests and RNNoise WER must be completed in an environment with the real package.**

## Direct sources

1. Xiph RNNoise source: https://github.com/xiph/rnnoise/blob/main/src/denoise.c
2. Z. Peng, `pyrnnoise` API/release 0.4.5: https://pypi.org/project/pyrnnoise/0.4.5/
3. Valin, J.-M. (2018), *A Hybrid DSP/Deep Learning Approach to Real-Time Full-Band Speech Enhancement*, MMSP 2018: https://jmvalin.ca/papers/rnnoise_mmsp2018.pdf
4. Internal project: https://github.com/mbiehl66/SSB-Lab/blob/main/experiments/dpdf-ceiling-tradeoff-20261106/FINAL_REPORT.md
5. Internal project: https://github.com/mbiehl66/SSB-Lab/blob/main/experiments/dpdf-onset-recovery-20261106/STATE_ATTACK_DIAGNOSTIC_20261106.md