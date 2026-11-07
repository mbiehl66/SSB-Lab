# SSB Speech Lab — matched RNNoise three-way WER comparison with DPDFNet-2

**Completed 7 November 2026.** Experimental, descriptive, **not a production preset validation**. Actual genuine RNNoise native C model (from the user-supplied pyrnnoise 0.4.5 wheel) and matching previously measured DPDFNet-2, evaluated on the identical noisy waveforms.

## Headline results

All five processing paths operate on the same three test-clean recordings with the same isolated Gaussian or recorded-solar noise mixtures, no conventional suppression. Lower word error rate (WER) is better. Exactly **536 reference words** in each noise/SNR condition. The bold entry is the smallest WER among the tested five conditions **on this very small pilot sample**, not a validated best model.

| Noise | SNR (dB) | Raw WER % | DPDF WER % | RN stock WER % | RN fast-rise WER % | RN onset-floor WER % | Fast − stock (pp) | Floor − stock (pp) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gaussian | -10 | 111.57 | **91.79** | 142.91 | 135.26 | 114.55 | -7.65 | -28.36 |
| gaussian | -5 | 102.80 | **68.66** | 80.97 | 83.40 | 81.16 | +2.43 | +0.19 |
| gaussian | 0 | 48.69 | **45.34** | 60.63 | 61.01 | 67.54 | +0.37 | +6.90 |
| gaussian | 5 | **26.49** | 38.43 | 33.96 | 35.45 | 34.51 | +1.49 | +0.56 |
| solar | -10 | 112.87 | **49.44** | 96.64 | 122.20 | 90.67 | +25.56 | -5.97 |
| solar | -5 | 47.76 | **23.32** | 68.10 | 80.41 | 67.16 | +12.31 | -0.93 |
| solar | 0 | 21.46 | **11.94** | 38.62 | 38.43 | 39.18 | -0.19 | +0.56 |
| solar | 5 | 11.19 | **5.04** | 21.08 | 18.10 | 19.78 | -2.99 | -1.31 |

**Clean bandlimited controls:** Raw 3.92% | DPDF 4.10% | RN stock 3.92% | RN fast-rise 3.17% | RN floor 4.48%. No noise reduction is necessary in this condition, so a small ASR change here should not be mistaken for a noise suppression improvement.

**Pooled across SNR within each noise family (for description only, not optimal setting selection):**

**gaussian:** unprocessed: 72.39%, dpdfnet2: 61.05%, rn-stock: 79.62%, rn-fast-rise: 78.78%, rn-onset-floor: 74.44%

**solar:** unprocessed: 48.32%, dpdfnet2: 22.43%, rn-stock: 56.11%, rn-fast-rise: 64.79%, rn-onset-floor: 54.20%

### Main comparison

The native RNNoise results are **genuine, not simulated**. WER can exceed 100% if the recognizer produces insertions/hallucinated words. At weak SNR, RNNoise can perform worse than both DPDF and the unprocessed control. Onset corrections are context-dependent; a beneficial case at one SNR or voice may be worse elsewhere. We deliberately made **no post-hoc adjustment** to the onset detector, lookahead or floor after seeing WER.

Paired-case descriptive counts (one of 24 cases = one voice × one family × one SNR):

- rn-stock-vs-dpdfnet2: fewer errors in 1 cases, more errors in 23, ties in 0; pooled ΔWER +26.12 percentage points.
- rn-fast-rise-vs-dpdfnet2: fewer errors in 1 cases, more errors in 23, ties in 0; pooled ΔWER +30.04 percentage points.
- rn-fast-rise-vs-rn-stock: fewer errors in 8 cases, more errors in 15, ties in 1; pooled ΔWER +3.92 percentage points.
- rn-onset-floor-vs-dpdfnet2: fewer errors in 1 cases, more errors in 23, ties in 0; pooled ΔWER +22.57 percentage points.
- rn-onset-floor-vs-rn-stock: fewer errors in 12 cases, more errors in 7, ties in 5; pooled ΔWER -3.54 percentage points.

One unit of WER improvement is not a direct measure of preservation of a particular /s/, /t/, or initial consonant: Whisper also hallucinates and substitutes words for reasons unrelated to phonetic masking. Refer to `results/all_matched_wer.csv` for full hypothesis/reference text and S/D/I counts before attributing causal mechanisms.

## Measurements and signal path

* Input audio: three distinct LibriSpeech test-clean narrators, 75–89 s each. Exact scored reference passages: 188, 197 and 151 words, total **536**.
* Noise: independent seeded Gaussian noise, and the user's real solar-installation MP4 noise repeated across each recording; 300–3100 Hz bandlimited, fifth-order Butterworth filter at 8 kHz applied **once**. Full-recording RMS SNR values −10, −5, 0, +5 dB; not speech-active SNR. Solar recording is not independently verified fully speech-free.
* No Wiener, time-frequency mask, spectral suppressor, impulse blanker, noise gate, AGC, extra speech gain, or global dry-signal mixing. All paths see the same exactly generated noisy input.
* DPDFNet-2: archived authentic user ONNX results from `experiments/rnnoise-dpdf-wer-pilot-20261106/results/per_clip_wer.csv`. Re-scored initial unprocessed ASR control against the previous archived hypothesis successfully. DPDF was **not rerun**; the identical input generator, ASR checkpoint and reference span were reused.
* RNNoise: 48 kHz mono, 480-sample/10 ms frames, real bundled `librnnoise.so` with built-in weights, PCM16 quantization as in the official `pyrnnoise` binding. Native acoustic delay measured by cross-correlation at approximately 20 ms and removed before ASR. RNNoise VAD probabilities are input-frame aligned.
* ASR: original local faster-whisper `base.en`, beam 5, temperature 0, English, no Whisper VAD, no cross-segment prompt carryover, 16-kHz resampled model output, score after manifest `eval_start_s` using exactly the same normalization and Levenshtein S/D/I algorithm as the DPDF pilot.
* New RN conditions: stock, postmodel 20-ms future-gain onset adjustment with 0.94 retention, and a 0.32 onset-triggered spectral replenishment for 50 ms (taper after 30 ms) over 400–3100 Hz. The latter is an **estimated transfer-gain floor correction**, **not** a native gain-floor guarantee or an oracle phoneme detector. Onset detector VAD threshold 0.65, VAD off 0.40, input energy rise criteria, 250 ms refractory; all fixed *before* experiment. Corrections are spectrally localized and not continuous wet/dry blending. Estimated buffered additional delay: >=40 ms for fast-rise and >=20 ms for floor, making these Casual-mode candidates only.

## Noise-only false-trigger diagnostic

60 s of independently constructed **noise-only** per noise family/SNR using the same noise realizations and RMS levels as the paired mixtures. This probes whether a speech-onset controller leaks noise when speech is absent, but the solar recording may contain unverified non-noise content and the diagnostic is one realization.

- gaussian: 0, 0, 0, 0 false triggers/min at SNR −10, −5, 0, +5 dB
- solar: 0, 0, 0, 1 false triggers/min at SNR −10, −5, 0, +5 dB

At +5 dB solar-noise level, the single false-onset triggered the spectral floor: overall 60-second noise attenuation changed from 43.56 dB for stock to 39.06 dB for the onset-floor variant (same measurement window). The fast-rise condition preserved attenuation (43.56 dB). A single transient can account for a large RMS change even when rare. This is a reason **not** to deploy onset-floor blindly and to inspect noise-only recordings and false-trigger behavior.

Speech-mixture detected onset count range: 17–99 per complete 75–89 s recording. Without hand-labeled ground-truth onsets, that count does not establish onset precision or consonant preservation.

## Interpretation and limitations

1. This is a genuine head-to-head *within the three provided test excerpts*, not a claim about general radio performance. Three speaker clusters are too few for reliable population inference or a robust WER margin. Treat apparent wins and losses as pilot observations only.
2. Stock RNNoise has no user-tunable gain-rise attack: `rnnoise-main/src/denoise.c` uses `g[i] = MAX16(g[i], .6f*st->lastg[i])`, a **limit on gain decrease** (attenuation increase). This helps avoid abrupt suppression but does not directly recover a clipped consonant onset.
3. Both tested variants are **postmodel signal corrections**, not changes to RNNoise weights or built-in RNN state. The fast-rise version uses extra future lookahead; the floor version can reintroduce noise at false triggers. Neither is approved for low-delay Contest mode. For native integration, changing C gain smoothing would be a distinct experiment from these methods.
4. SNR-dependent behavior and noise type must be validated on **new** speakers/receiver recordings, and subjective assessment should check whether short unvoiced consonants and speech continuity are maintained. WER is the prespecified primary outcome; noise comfort is secondary.
5. The DPDF reference here is the previously measured unrestricted DPDF model, *not* the separately evaluated attenuation-capped 15/20/30 dB variants. Do not pool WER numbers with earlier cap studies using other samples as though they are directly matched.

## Reproduction and audit

Run `python -m unittest -v test_rn_variants.py test_integration.py` (12 passing tests), `python run_threeway.py`, `python analyze.py`, and `python noise_only_diagnostic.py`. `results/per_clip_wer.csv`: 81 RN observations; `results/all_matched_wer.csv`: 135 combined RN/DPDF/raw observations; `results/confirmed_pooled_wer.csv`: 45 pooled rows; `results/onset_diagnostics.json`: all causal trigger timestamps and correction frame counts; `noise_only.json`: noise-only triggers and attenuation; `results/provenance.json`: parameter and model audit; `full_run.log`: timing and output record. No training was performed, no original model weights were altered, and no live app settings were changed.

References: [original RNNoise source](https://github.com/xiph/rnnoise/blob/main/src/denoise.c), [PyPI pyrnnoise 0.4.5](https://pypi.org/project/pyrnnoise/0.4.5/), [SSB Lab previous paired pilot](https://github.com/mbiehl66/SSB-Lab/tree/main/experiments/rnnoise-dpdf-wer-pilot-20261106).