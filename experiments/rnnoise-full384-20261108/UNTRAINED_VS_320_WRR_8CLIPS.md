# Random-initialization full-width RNNoise versus trained checkpoint — 2026-11-08

**Completed, matched 48-recording beam-2 evaluation.** This baseline is the **untrained, randomly initialized** full-size (2,884,769-parameter) RNNoise-topology network with the project's custom 8 kHz features, **not the original stock pretrained Xiph RNNoise**. The original initialization seed is 397 from `full384_train.py`.

All conditions reuse the eight test speakers, same fixed Gaussian noise, SNR grid (−10, −5, 0 dB), separate QSB/non-QSB passages, four-second noise-only settling lead, reference transcripts, and Faster-Whisper base.en beam=2 settings of [the matched WER study](MATCHED_BEAM2_WER_8CLIPS.md). Trained model = **320 optimizer updates**, 124 under continuous 20-second BPTT. **WRR = (N − S − D)/N × 100**; WRR does not penalize insertions. The headline table discards the **single highest-WER clip for each processor within each eight-clip bucket**, as per [the project protocol](../../docs/ASR_EVALUATION_PROTOCOL.md).

## Word recognition rate (WRR, %): higher is better

| SNR | QSB | Raw | DPDFNet-2 | Untrained random RN | Trained RN (320) | Train − random (pp) |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 dB | No | 8.27 | **10.69** | 2.51 | 7.53 | +5.02 |
| −10 dB | Yes | 5.50 | **8.67** | 4.63 | 6.37 | +1.74 |
| −5 dB | No | 21.37 | **33.54** | 23.55 | 21.04 | −2.51 |
| −5 dB | Yes | 14.66 | **31.65** | 16.77 | 21.59 | +4.82 |
| 0 dB | No | 59.08 | **61.09** | 56.25 | 48.26 | −7.99 |
| 0 dB | Yes | 51.61 | **56.25** | 51.61 | 43.82 | −7.79 |

## Corresponding WER (%): lower is better

| SNR | QSB | Untrained RN | Trained RN (320) |
|---:|:---:|---:|---:|
| −10 dB | No | 121.0 | 103.3 |
| −10 dB | Yes | 106.8 | 150.2 |
| −5 dB | No | 86.5 | 87.5 |
| −5 dB | Yes | 89.2 | 88.6 |
| 0 dB | No | 50.4 | 65.8 |
| 0 dB | Yes | 52.8 | 64.7 |

At **0 dB**, training made recognition worse by roughly eight WRR percentage points in both fading and non-fading conditions. The same direction of degradation is obtained with **all eight clips kept** (trained minus untrained WRR −9.43 pp without QSB, −8.01 pp with QSB) and **common seven-clip exclusion** (−11.18 pp and −7.26 pp respectively). The −10 dB QSB WRR improvement does not imply lower WER: ASR insertions were substantially worse for the trained model. Under paired common-exclusion, its −10 dB QSB WRR was actually 0.4 pp **lower**.

**Interpretation:** This is a deliberately untrained network sanity control, not an operationally useful denoiser: randomly initialized gains typically behave more like nonselective attenuation and need not recover speech. Deterioration at 0 dB indicates that these early optimization updates did not improve held-out intelligibility of the **custom-feature network**; possible target/ASR/perceptual mismatch requires further experiments. It does not establish a failure of fully trained **native Xiph RNNoise**. The stock pretrained native model remains unmeasured under the present beam-2/eight-speaker protocol.

**Reproducibility:** The conversation artifact `SSB_RNNoise_Untrained_vs_320_WRR_20261108.zip` contains `score_untrained_large.py`, the complete 48-clip untrained hypotheses and S/D/I, and the 72-row all-eight / per-engine-trimmed / common-exclusion WRR+WER audit. These are separate downloadable files rather than GitHub binary/audio artifacts. See [matched evaluation study](MATCHED_BEAM2_WER_8CLIPS.md) for the common test corpus and processing methodology.
