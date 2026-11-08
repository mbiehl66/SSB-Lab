# Full RNNoise-topology asymmetric speech-preservation loss: matched development pilot (2026-11-08)

**Status: completed exploratory ablation; no generalizable WRR advantage shown, not deployed.** The 2,884,769-parameter network uses experimental **custom 8 kHz spectral features**, **not** a pretrained native 48 kHz Xiph RNNoise checkpoint. The original stock RNNoise weights have not been included in this comparison.

## Objective and matched intervention

Following the 0 dB gain-floor diagnosis, we tested whether penalizing *underprediction* of a gain target in clearly speech-dominated cells would improve recognition. We retained the original weighted spectral gain/VAD loss and added a differentiable asymmetric term: `2.0 * mean[band_weight * onset_weight * speech_weight * clean_VAD * ideal_gain² * ReLU(target_gain^.25 - predicted_gain^.25)²]`. Ideal gains and clean VAD are **training-only labels**; no clean signal or nominal SNR is used at inference.

Both branches started from the **same 320-update checkpoint with identical AdamW optimizer state**, used LR 0.0003, batch size 2, one full **20-second backpropagation** graph per training passage, the same 48 steps (96 drawn training examples from prepared 800 QSB-arm passages), and identical data order. **The only training intervention is the loss function.** The 320-update original model was also evaluated unchanged.

Inference held the same previously developed **causal frequency-dependent adaptive gain floor** fixed on all three RNNoise variants, to prevent post-processing from confounding the training-loss comparison. DPDFNet-2 and raw input serve as acoustic references; the DPDF weights are unchanged.

## Prespecified ASR development evaluation

Eight new speaker-disjoint LibriSpeech test-clean speakers: 5639, 5683, 61, 672, 6829, 6930, 7021, 7127. Independent noise seeds per speaker, held constant across processors and SNRs; nominal Gaussian SNR −10/−5/0 dB, QSB present/absent, four-second noise-only lead and continuous passages thereafter. **48 distinct acoustic clips × 5 processors = 240 ASR transcripts.** Supplied Faster-Whisper base.en, beam **2**, no VAD, no prompt carry-over. WRR = (N−S−D)/N ×100 (primary, does not penalize insertions); WER=(S+D+I)/N ×100 (secondary). Headline score excludes each processor's **single highest-WER clip** from eight; **all-eight and common raw-worst seven** also audited.

## Primary WRR (%; higher better; processor-specific 7/8 exclusion)

| SNR | Test QSB | Raw | DPDFNet | RN original 320 | RN old-loss +48 | RN asymmetric +48 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 dB | No | 3.3 | **8.6** | 3.4 | 5.0 | 4.2 |
| −10 dB | Yes | 3.4 | 6.2 | 6.2 | 5.5 | **7.6** |
| −5 dB | No | 19.3 | **35.6** | 22.7 | 26.4 | 25.0 |
| −5 dB | Yes | 20.4 | **35.8** | 20.7 | 25.4 | 23.5 |
| 0 dB | No | 60.2 | **68.2** | 64.6 | 64.1 | 65.1 |
| 0 dB | Yes | 61.6 | **65.9** | 62.4 | 61.3 | 60.7 |

## Corresponding WER (%; lower better; same 7/8 rule)

| SNR | QSB | Raw | DPDFNet | RN 320 | RN old +48 | RN asymmetric +48 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 | No | 116.8 | 104.2 | **97.9** | 99.8 | 119.4 |
| −10 | Yes | 104.4 | 103.6 | 106.5 | 95.4 | **94.9** |
| −5 | No | 101.4 | **72.9** | 84.4 | 89.0 | 88.6 |
| −5 | Yes | 125.0 | **73.0** | 84.8 | 86.1 | 83.5 |
| 0 | No | 47.9 | **37.3** | 41.7 | 41.9 | 40.6 |
| 0 | Yes | 45.5 | **40.4** | 43.9 | 45.8 | 44.3 |

## All eight speakers (no exclusion): WRR (%)

| SNR | QSB | Raw | DPDFNet | RN 320 | Old +48 | Asymmetric +48 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 | No | 4.8 | 8.6 | 5.9 | 4.5 | 6.1 |
| −10 | Yes | 4.1 | 6.5 | 7.0 | 6.2 | 6.8 |
| −5 | No | 18.2 | 33.4 | 21.4 | 25.1 | 23.9 |
| −5 | Yes | 18.7 | 33.4 | 21.5 | 23.7 | 22.7 |
| 0 | No | 58.7 | 65.4 | 61.8 | 59.9 | 62.1 |
| 0 | Yes | 59.3 | 63.5 | 59.7 | 57.6 | 56.9 |

## Strictly paired all-eight WRR effect: asymmetric minus old-loss (+48), bootstrap 95% CI in percentage points

| SNR | QSB | WRR change | Speaker-cluster bootstrap 95% interval |
|---:|:---:|---:|---:|
| −10 dB | No | +1.5 | [−2.4, +6.6] |
| −10 dB | Yes | +0.6 | [−2.5, +4.3] |
| −5 dB | No | −1.1 | [−6.5, +4.0] |
| −5 dB | Yes | −1.0 | [−5.9, +3.9] |
| 0 dB | No | +2.3 | [−1.2, +5.6] |
| 0 dB | Yes | −0.7 | [−9.5, +5.5] |

All six intervals include zero; they are descriptive with only eight speaker clusters and one Gaussian noise realization per speaker. The separate own-worst exclusions can change the sign of contrasts and should not be treated as strictly paired evidence.

## Spectral diagnostics

On the same **16 held-out 20-second validation passages per fade arm**, after 48 additional updates:
- **No QSB:** original gain/VAD loss old-loss branch **0.32459**, asymmetric branch **0.33578**. New combined loss old-loss branch 0.44564 versus asymmetric **0.42721**.
- In speech-dominated cells, mean predicted gain old-loss branch **0.46643**, asymmetric **0.55375**. In speech-free frames 0.00546 versus 0.01053.
- Similar directions under QSB. This confirms the objective changes suppression, **not** that the speech becomes more recognizable.

## Decision and limitations

**Do not promote the asymmetric objective or replace DPDFNet on this evidence.** The revised loss won only two of six own-trimmed WRR buckets and shows no reliable matched all-eight advantage. The current experiment tested only **48** additional updates from an earlier *undertrained* custom-feature model; this cannot resolve convergence behavior after full RNNoise-scale training. Do not retune to this development set and treat the same eight speakers as fresh confirmation.

No human listening test or annotated live HF reception in this pilot. Extreme weak-signal Whisper insertion bursts remain a concern; report WER alongside WRR. No production audio-chain defaults were changed.

The complete experiment package delivered in the project conversation contains two **resumable checkpoint files** (34 MB each; both preserve AdamW moments and training history), source scripts, all 240 exact transcripts, S/D/I counts, acoustic hashes/seeds, per-processor trim results, paired common-exclusion and bootstrap calculations, and five passing full-context/loss tests. Large audio sources and feature matrices are not committed to GitHub. Related studies: [adaptive-floor confirmation](ADAPTIVE_FLOOR_CONFIRMATION_8CLIPS.md), [gain-floor diagnosis](GAIN_FLOOR_BAND_DIAGNOSIS.md), [full BPTT correction](BPTT20_CORRECTION.md), [ASR protocol](../../docs/ASR_EVALUATION_PROTOCOL.md).

Original RNNoise: https://github.com/xiph/rnnoise
