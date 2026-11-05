> **INVALIDATED FOR BACKGROUND-NOISE BENCHMARKING (2026-11-05):** User inspection of the listening samples revealed an interfering voice in the supposed regular-radio noise source. The noise-generator code used an unverified segment from a French radio QSO. Accordingly, all WER interpretations and per-SNR filter rankings below are withdrawn for the intended single-speaker-plus-noise task; data remain for audit only. See [ERRATUM_SPEECH_CONTAMINATION.md](ERRATUM_SPEECH_CONTAMINATION.md).

# SSB Speech Lab — Regular HF radio noise: conventional→DPDF optimization pilot

**Date:** 5 November 2026. **Status:** completed exploratory, small-sample evaluation; **not** an independently established production preset. This project contains actual measured ASR outputs, including raw/unfiltered WER. The earlier experiments with solar/furnace noise are excluded, as is RNNoise.

## Key results

The strongest result is **not** that a fixed conventional-first chain is superior. In this particular offline radio-bandlimited experiment, direct DPDFNet-2 on the unfiltered mixture generally achieved lower WER than passing the same mixture through the offline receiver front-end (impulse blanker and bandpass) and then DPDF, even when conventional settings were zero. This indicates that **front-end effects must be isolated** before interpreting any conventional-vs-neural comparison.

For the **held-out two development-set speakers (86 reference words per SNR)**, WER (%) was:

| Input SNR | Raw, no filtering | Receiver front end, conventional 0/0/0 | Conventional 5/15/25 only | Front end→DPDF full | Conventional 5/15/25→DPDF full | Raw→DPDF full | Raw→DPDF 20 dB floor |
|---:|---:|---:|---:|---:|---:|---:|---:|
| −10 | 98.84 | 98.84 | 97.67 | 97.67 | 97.67 | **94.19** | 96.51 |
| −5  | 97.67 | 100.00 | 100.00 | 73.26 | 84.88 | 91.86 | **68.60** |
| 0   | 47.67 | 95.35 | 90.70 | 37.21 | 45.35 | **22.09** | 31.40 |
| +5  | 6.98  | 11.63 | 12.79 | 16.28 | 17.44 | 9.30 | **5.81** |
| +10 | **3.49** | 6.98 | 5.81 | 6.98 | 8.14 | 4.65 | 4.65 |

The table is **not evidence of statistically significant superiority**: at these word counts one altered word at a given SNR changes the pooled WER by ~1.16 percentage points. Observed speaker responses are heterogeneous, particularly below 0 dB. Moreover, all tested speakers share the same radio-noise source, so this is a **speaker holdout, not a noise-source holdout**.

The corresponding mean SI-SDR of the raw mixtures at SNR −10/−5/0/+5/+10 was **−10.45/−5.40/−0.38/+4.64/+9.65 dB**. For raw→DPDF full it was **−9.91/+0.13/+6.16/+10.25/+15.06 dB**, respectively. Thus, at 0 to +10 dB, the measured clean-reference SI-SDR improved by about **5.4–6.5 dB** without the receiver front-end. SI-SDR is a clean-reference distortion metric, **not** quiet-region noise attenuation and **not** an actual live-radio SNR estimate.

### Development-set corroboration

Three different speakers (130 reference words per SNR), same radio-noise excerpt:

| SNR | Raw unfiltered WER | Conventional 5/15/25 only | Front→DPDF full | 5/15/25→DPDF full | Raw→DPDF full | Raw→DPDF floor20 |
|---:|---:|---:|---:|---:|---:|---:|
| −10 | 114.62 | 97.69 | 99.23 | 98.46 | **96.92** | 100.00 |
| −5 | 100.00 | 100.00 | 93.85 | 93.85 | 90.77 | **83.85** |
| 0 | 77.69 | 98.46 | 82.31 | 83.85 | **65.38** | 74.62 |
| +5 | 44.62 | 70.77 | 57.69 | 56.92 | **41.54** | 46.15 |
| +10 | 17.69 | 46.15 | not evaluated | not evaluated | **16.92** | 17.69 |

WER can exceed 100% when ASR inserts extra words. Values are pooled word-error counts divided by pooled reference words, **not** an average of per-speaker percentages. The source CSVs preserve all individual references, decoded hypotheses, errors, and model output delay measurements.

## Conventional standalone versus joint optimization

Predeclared conventional candidates included **0/0/0; 2/10/20; 5/15/25; 5/30/65; 10/25/50** (Wiener / time-frequency mask / spectral, percentages). Additional candidate strengths are defined in the script and partially explored. The processing order was **Wiener → mask → spectral**. Both the standalone output and its combination with DPDF were explicitly tested. The 0/0/0 baseline has a *common receiver front end*; the separate raw baseline has **no filtering at all**.

On the three development speakers, the standalone best of these settings by SNR was:

- **−10 dB:** 5/15/25, 97.69% WER, versus front-end-only 104.62%.
- **−5 dB:** 5/15/25 and 5/30/65 both 100.00% WER, versus front-end-only 113.85%.
- **0 dB:** 0/0/0 (tie with 5/15/25) at 98.46%.
- **+5 dB:** 2/10/20 at 66.92%, versus front-end-only 73.08%.
- **+10 dB:** 0/0/0 at 40.00%.

These are **development-only minima**, not validated per-SNR production profiles. Selecting conventional-only minima **does not** establish joint minima: at 0 dB, direct DPDF with the front end had 82.31% WER while 5/15/25→DPDF had 83.85%. On one −5 dB clip, 5/15/25→DPDF with a 20 dB floor improved from 84.09% to 79.55% compared with front→DPDF, **despite conventional-alone WER remaining at 100%**. That is exactly the type of interaction worth testing, but it did **not** generalize as a consistent gain across other speakers.

A full factorized joint grid was **not exhaustively evaluated**; in particular, the strongest conventional combinations were tested with DPDF on fewer speakers than the two leading combinations. Further tuning would require larger matched samples and independent noise captures. No final SNR lookup or live-application defaults were changed.

## Methods and validity boundaries

- **Speech:** five disjoint LibriSpeech `dev-clean` speakers, three for exploration (422, 2902, 3576) and two held out (2078, 174). One target utterance per speaker, ~17–18 seconds long, preceded by **10 seconds of speech-plus-noise warm-up** from another chapter utterance by the same speaker. All WER scoring excludes warm-up. The final `test-clean` split was not used.
- **Regular HF noise:** first 7.5 seconds of the provided `HAM 40m French radio 2021-11-28 7105.0kHz.wav by klankbeeld.mp3`, looped with reverse joins and deterministic speaker offsets. Earlier project notes treated this opening as an inter-call/noise-dominant interval, but absence of foreign-language speech has **not been independently verified by listening**. Thus, speech contamination cannot be completely ruled out.
- **Radio channel simulation:** clean audiobook speech and the sampled noise were independently band-limited to **250–2950 Hz before mixing**. The noise amplitude was adjusted to the requested nominal input SNR. This is a synthetic mixture using real recorded radio interference, **not an actual weak-signal received English QSO**.
- **Conventional chain:** supplied `broadband_chain.py` Python offline *prototype*, **not** bit-identical to the application's real-time JavaScript AudioWorklet. Front-end `impulse_blank` and Butterworth `bandpass` were supplied by `dsp.py`. Because both source speech and the front-end apply band limitation, **double filtering is a plausible source of elevated WER**. This must be checked in live-equivalent worklet tests before changing the app.
- **Neural model:** supplied `dpdfnet2_8khz(1).onnx`, with library instantiated explicitly as `StreamEnhancer(model='dpdfnet2_8khz',onnx_path=...)` (critical: explicit 8-kHz model metadata). Its observed output delay was **640 samples / 40 ms at 16 kHz**, corrected before time-aligned comparisons. The first attempted 16-kHz-default model run was invalidated and excluded from the reported files.
- **Experimental 20 dB floor:** STFT per-bin output magnitude is constrained to at least 20 dB below the time-aligned input magnitude. The model output phase is preserved, and **no wet/dry mixing** is applied. This is a research postprocessor and is **not claimed to match** the integrated application's suppression-ceiling implementation.
- **ASR:** offline Faster-Whisper `base.en`, int8 CPU, fixed English decoding with beam size 1, no external VAD, no previous-text conditioning; capped 128 new tokens to avoid excessive hallucinations on heavily corrupted utterances. Clean reference examples were checked for reasonably complete transcription.
- **Measurement:** pooled word-level WER and clean-reference SI-SDR. No independent live reception, real-QSO transcript, listening panel, noise-class holdout, or statistical inference with adequate power. Changes of only a few words must not be interpreted as robust improvements.

## Implications for the next engineering step

1. Preserve **raw unfiltered** and **front-end with 0/0/0** as separate baselines in every SNR table. Isolate receiver bandpass, blanker, conventional chain and neural postprocessor contributions rather than treating front end as harmless.
2. Optimize conventional **standalone and joint** WER separately. A conventional profile that worsens standalone WER can still be a useful DPDF input, but development findings are not evidence of replication.
3. Prioritize the direct-DPDF path and very light conventional candidates; do not assume 5/30/65 or 10/25/50 is advantageous as a neural predecessor.
4. At **0 dB and below**, rank settings primarily by held-out pooled WER, then noise/SI-SDR. At **positive SNR**, impose an explicit WER-deterioration tolerance relative to **raw** before using SI-SDR/noise reduction as a tiebreaker.
5. Validate with multiple independent speech-free radio-noise captures and more speakers before introducing automatic SNR-dependent presets. The current result is a **pilot**, not a demonstrated operating recommendation.

## Files

- `results.csv`: 201 development per-candidate results; `validation.csv`: held-out speaker results; `summary.csv`: word-weighted matched summaries for configurations present on every speaker.
- `run_regular_radio.py`: resumable synthetic-mixture experiment with raw, front, conventional, DPDF and 20/25 dB floor variants.
- `make_summary.py`, `test_regular_radio.py`: summary and unit checks.
- `create_listening.py`, `listening/`: matched WAVs for qualitative inspection, with one common gain per comparison (no output-by-output loudness normalization).

**Source code and original data:** the user-supplied `SSB_Speech_Lab_v4_2_0_Complete_Clean.zip`, `dev-clean.tar.gz`, `SSB Recordings.zip`, `wisper.zip`, and `dpdfnet2_8khz(1).onnx`. No external scientific literature is invoked for these measured results.