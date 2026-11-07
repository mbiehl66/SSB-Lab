# Radio RNN v0.4/v0.5 versus DPDFNet-2 — paired SSB WER evaluation

**Date:** 7 November 2026  
**Status:** Completed paired exploratory WER evaluation. Neither checkpoint nor live application modified.  
**Decisive criterion:** Word error rate (WER) from identical speech/noise mixtures and a single local Faster-Whisper base.en scoring environment, not STOI or perceived noise attenuation.

## Experimental design

- User-supplied genuine PyTorch `radio_v04.pt` and `radio_v05.pt` checkpoints from `SSB_Radio_RNN_v0_5_results(2).zip` were used with their own `code/radio_rnn.py` implementation. v0.5 is **not stock RNNoise**; it is an independent 8-kHz GRU mask denoiser. Its historic v0.5 project evaluation optimized STOI/ESTOI, not transcript WER.
- Three long LibriSpeech `test-clean` passages (speakers 260, 3729, 7127), **536 words** per noise/SNR condition. Each 60–80 s scored passage follows 10–18 s audio preceding the evaluation boundary. Three speakers are a small sample; repeated noise realizations are not independent speakers.
- Input: original clean 16-kHz FLAC -> 8-kHz resampling -> one shared causal 300–3100 Hz, order-5 Butterworth receive bandpass -> deterministic Gaussian hiss or provided `Solar noise 1a.mp4` interference, adjusted to input SNR −10, −5, 0, +5 dB; independent seed per speaker/condition.
- **Conventional suppression (Wiener, mask, spectral, gates) bypassed before all neural networks**, as specified by user. This is not the v0.5 training front end, which used a 250–2950 Hz four-pole bandpass, impulse blanker and interference processing; domain mismatch can contribute to its performance.
- DPDF: genuine supplied `dpdfnet2_8khz(1).onnx`, unmodified; standard pipeline's 50-ms observed alignment used, without an experimental magnitude cap or dry mix. This is **not** the user's separate experimental continuity-trained DPDF model 05, which is unavailable in this run.
- Radio v0.4: original 90% processed / 10% input blend. Radio v0.5: **unblended (100%)**, historic **90%**, and exploratory **85%** processed variants. The blends are separate exploratory conditions, not a requirement to blend DPDF.
- ASR: local Faster-Whisper base.en, `beam_size=5`, deterministic temperature=0, VAD off; all six conditions were re-scored in the **same runtime**. We detected a one-word difference on the clean control versus a previous experiment's archive, so we did not combine archived DPDF WER with the new Radio RNN scores.
- Word-level S/D/I are computed using a fixed normalization (lowercase with punctuation removed, apostrophes retained). WER = (S+D+I) / N.
- Input levels not normalized after processing; no test-case-specific model tuning. Full transcripts and measured error decompositions are archived.

## Results by noise/SNR

| Noise | SNR | Raw | DPDF-2 | Radio v0.4 (90%) | Radio v0.5 (100%) | Radio v0.5 (90%) | Radio v0.5 (85%) |
|---|---:|---:|---:|---:|---:|---:|
| gaussian | -10 dB | 111.6% | 91.8% | 153.0% | 120.1% | 156.9% | 162.5% |
| gaussian | -5 dB | 102.8% | 68.7% | 103.0% | 128.0% | 120.9% | 97.9% |
| gaussian | 0 dB | 48.7% | 45.3% | 52.6% | 74.6% | 61.4% | 73.3% |
| gaussian | 5 dB | 26.5% | 38.4% | 31.9% | 40.1% | 44.2% | 41.2% |
| solar | -10 dB | 112.9% | 49.4% | 142.4% | 150.7% | 184.5% | 141.8% |
| solar | -5 dB | 47.8% | 23.3% | 62.9% | 156.0% | 81.2% | 79.5% |
| solar | 0 dB | 21.5% | 11.9% | 42.0% | 57.6% | 50.6% | 48.9% |
| solar | 5 dB | 11.2% | 5.0% | 11.9% | 20.3% | 13.4% | 13.1% |

## Pooled results: 24 noisy recording conditions (4,288 repeated reference-word instances)

| Engine | WER | S | D | I |
|---|---:|---:|---:|---:|
| Raw | 60.4% | 1932 | 200 | 456 |
| DPDF-2 | 41.7% | 1391 | 186 | 213 |
| Radio v0.4 (90%) | 75.0% | 2020 | 364 | 830 |
| Radio v0.5 (100%) | 93.4% | 2533 | 232 | 1242 |
| Radio v0.5 (90%) | 89.1% | 2170 | 380 | 1272 |
| Radio v0.5 (85%) | 82.3% | 2125 | 292 | 1111 |

DPDF has fewer word errors than the four Radio RNN configurations in respectively: radio_v04_90 23/24 (Radio wins 1, ties 0), radio_v05_pure 23/24 (Radio wins 1, ties 0), radio_v05_90 23/24 (Radio wins 1, ties 0), radio_v05_85 23/24 (Radio wins 1, ties 0).

## Clean-speech control (536 reference words)

- Raw: 3.73% (20 errors)
- DPDF-2: 3.54% (19 errors)
- Radio v0.4 (90%): 5.22% (28 errors)
- Radio v0.5 (100%): 4.48% (24 errors)
- Radio v0.5 (90%): 4.29% (23 errors)
- Radio v0.5 (85%): 4.48% (24 errors)

## Diagnostic: output-level scaling

On one exploratory −10 dB Gaussian condition (speaker 260), the unblended v0.5 output was about 20.8 dB lower in RMS than the noisy input. Multiplying the processed output by 2, 4 or 8 **did not improve WER**: respectively 154.8%, 146.3% and 118.1%, compared with 97.3% without scaling. These are unvalidated single-recording diagnostics; they indicate that simple amplitude correction alone is insufficient.

## Interpretation / limitations

- The study tests **as-delivered Radio RNN v0.4/v0.5**, not an optimized future radio-denoising architecture. A model trained with its historic DSP front end may work differently if that same front end is restored. The current experiment deliberately obeys the project finding that DPDF performs better when fed directly rather than after conventional suppressors.
- Large WER values are real counts and can exceed 100% when Whisper inserts many words. Deletion/substitution/insertion counts and transcripts should be inspected rather than equating WER mechanically with actual audible consonant loss.
- These three LibriSpeech test-clean recordings were previously used in DPDF/RNNoise research; this is a **reused matched pilot**, not a newly untouched final holdout. Source-speaker overlap with all of the synthetic Radio RNN training archives cannot be ruled out from available provenance.
- Three voices are insufficient for reliable generalization or formal noninferiority inference. Synthetic Gaussian hiss and one recorded solar source do not cover strong adjacent-channel interference, real QSB, station-specific equalization, AGC, CW or live contest conditions.
- Repeated words across noise/SNR conditions are not independent observations. Descriptive pooled WER is not a confidence interval or a population performance guarantee.
- The default DPDF network used for this comparison is not the separate continuity-trained model 05. Future tests should include it when its checkpoint is available.
- The original v0.5 report concluded v0.5 did not clear its STOI-based promotion threshold and showed some high-frequency correlated-speech retention loss; the present WER study provides new, differently measured evidence on intelligibility, not a correction to that prior reported STOI.

## Reproduction and verification

- `compare_v05_wer.py` reconstructs the same mixture seeds and re-scores all six engines.
- `test_matched.py` independently verifies four component/integration conditions: checkpoint shapes, bit-stable GRU frame chunks, native no-blend and blend arithmetic, and near-exact archived WAV reproduction for v0.4/v0.5 (RMSE ~1.8–1.9×10⁻⁵, archived PCM-16).
- `analyze_results.py` checks exactly 162 matched results, word error accounting and six conditions for each of 27 clip/condition combinations.
- Results: `results/per_clip_wer.csv`, `results/all_paired_wer.csv`, `results/compact_comparison.csv`, `results/overall.csv`, `results/pooled_verified.csv`, `results/manifest.json`, plus fixed-input listening clips.