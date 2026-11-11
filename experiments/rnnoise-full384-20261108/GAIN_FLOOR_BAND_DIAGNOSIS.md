# Full384 RNNoise 0 dB suppression diagnosis — November 8, 2026

**Status:** completed paired eight-clip diagnostic at 0 dB nominal SNR, Whisper base.en **beam=2**, separate no-QSB and QSB buckets. Primary WRR is `(N−S−D)/N × 100`, so insertions are **not** penalized; retain WER and S/D/I alongside it. This concerns the **320-update, 2.88-million-parameter, custom-8-kHz RNNoise-topology model**, not native stock RNNoise.

## Research question

Why did WRR deteriorate after training? Is the 1.5–3.1 kHz upper speech band merely being over-suppressed, or is it intrinsically more noise-dominated? Test simple level adjustment, global gain floors, and low-band-only versus high-band-only gain floors without retraining.

## Signal construction and per-band SNR

The earlier test's clean source recordings and noise mixtures were reconstructed exactly from the speech manifest, clean LibriSpeech samples, SNR/noise seeds and QSB model. Input frequency-band SNR was computed **before denoising**, excluding the 4-second noise-only lead. Each bucket has 8 independent test speakers.

| Input band | No QSB average SNR | QSB average SNR |
|---|---:|---:|
| 300–1300 Hz | **+3.38 dB** | **+2.87 dB** |
| 1500–3050 Hz | **−8.87 dB** | **−9.40 dB** |

The upper band is **much more noise-dominated** than the lower band, even at a nominal overall 0 dB SNR. Accordingly, removing upper-band energy alone is *not* evidence of damaging speech recognition; it may reflect appropriate noise suppression. Earlier claims of excessive upper-band speech removal based only on a clean-speech projection are **not sufficient to identify the cause**.

## Primary WRR (%) — per-processor highest-WER clip of eight excluded

| Intervention | No QSB | With QSB |
|---|---:|---:|
| Raw input | 59.08 | 51.61 |
| DPDFNet-2 (original output) | **61.09** | **56.25** |
| Trained RNNoise, original gain floor 0.10 | 48.26 | 43.82 |
| Trained RNNoise, RMS level-matched | 48.65 | 45.17 |
| Global gain floor 0.30 | 57.09 | 48.59 |
| Global gain floor 0.60 | 56.45 | 51.21 |
| 0.30 floor **only below ~1300 Hz** | 52.51 | 48.79 |
| 0.30 floor **only above ~1500 Hz** | 47.92 | 45.82 |

Selective floor profiles transition smoothly across 1300–1500 Hz; the unchanged part of each model's spectrum retains the native floor 0.10. Audio inference is on identical matched source mixtures and checkpoints; ASR is beam=2 with no VAD, no prompt carry-over and explicit 8→16 kHz audio resampling. Each variation is an inference diagnostic, not a separately trained model. Level-matching uses output gain with peak protection.

## All eight clips: WRR (%) without exclusion

| Intervention | No QSB | With QSB |
|---|---:|---:|
| Raw input | 56.76 | 50.53 |
| DPDFNet-2 | 58.90 | 55.34 |
| Trained RNNoise, original | 45.02 | 42.70 |
| Trained RNNoise, level matched | 45.37 | 43.95 |
| Global floor 0.30 | 54.98 | 47.33 |
| Global floor 0.60 | 55.16 | 49.82 |
| Low-band floor 0.30 | 50.71 | 46.98 |
| High-band floor 0.30 | 49.11 | 41.81 |

Paired **all-eight** comparisons versus the original trained model (cluster-bootstrap 95% intervals, 3,000 samples using test speaker as the cluster):

| Intervention | WRR change, no QSB | 95% CI | WRR change, QSB | 95% CI |
|---|---:|---:|---:|---:|
| Level-match | +0.36 pp | [−2.71,+3.25] | +1.25 pp | [−2.50,+4.94] |
| Global floor 0.30 | +9.96 pp | [+4.17,+17.37] | +4.63 pp | [+1.19,+7.84] |
| Global floor 0.60 | +10.14 pp | [+4.11,+17.71] | +7.12 pp | [+2.46,+12.27] |
| Low-band-only 0.30 | +5.69 pp | [+2.07,+10.36] | +4.27 pp | [+1.77,+6.28] |
| High-band-only 0.30 | +4.09 pp | [−0.34,+8.90] | −0.89 pp | [−7.23,+4.12] |

These are descriptive conditional intervals over only **eight** speaker clusters, with several tested interventions and one fixed Gaussian realization per speaker. They do not establish a production-optimal floor, causal physiological significance of a frequency region, or human intelligibility.

## Interpretation and decision

1. The user's observation is empirically supported: upper-band input SNR is approximately **12 dB worse** than lower-band input SNR. Upper-band suppression is therefore expected and is not automatically a defect.
2. **Output loudness alone is not the primary explanation**: level matching has little effect on WRR.
3. The learned mask is too aggressive **for word recovery under the tested conditions**: raising the floor helps on matched clips without retraining, even though it also restores noise. Less suppression improves WRR, but DPDFNet-2 remains superior.
4. A **lower-band-only** 0.30 floor yields a more robust WRR improvement than an upper-band-only 0.30 floor. Global floors can do better still, indicating interactions across bands. This favors investigating frequency-dependent, **SNR-adaptive** gain constraints rather than uniformly preserving all high-band content.
5. Distinguish **input band SNR** from mask values, clean-speech projection and ASR recovery. The test does not yet isolate whether preserved consonants, vowels or changes in temporal continuity caused gains.
6. Do not tune final production settings on this eight-speaker holdout. Test on new speaker-disjoint and noise-seed-disjoint clips with beam=2, eight clips per bucket, separately at −10, −5 and 0 dB; retain all-eight, per-method trimmed seven and common-exclusion seven plus listening tests.

**Code/data provenance:** diagnosis in the conversation's `/mnt/data/rnnoise_diagnosis_20261108/`; exact 0 dB baseline inputs and checkpoints from the 2026-11-08 matched full384 evaluation. The original matched protocol and scores are in [MATCHED_BEAM2_WER_8CLIPS.md](MATCHED_BEAM2_WER_8CLIPS.md). The 20-second BPTT correction is [BPTT20_CORRECTION.md](BPTT20_CORRECTION.md).
