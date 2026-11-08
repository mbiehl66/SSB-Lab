# No-QSB full384 RNNoise pilot: −10/−5/0/+5 dB and revised loss (2026-11-08)

**Completed controlled development pilot; not deployed.** We removed simulated QSB from both the new training arm and primary scoring, and added **+5 dB** to the SNR grid. Prior QSB experiments remain preserved; this protocol does not assert that constant-SNR speech is equivalent to fading speech.

## Design and provenance

- Eight speaker-disjoint LibriSpeech test-clean **development** passages per SNR (5639, 5683, 61, 672, 6829, 6930, 7021, 7127), **32 matched no-QSB acoustic conditions**. The same speech and Gaussian noise realization is scaled across all four SNRs for each speaker. The +5 dB signals are new SNR conditions for **previously scored speakers**, not independent confirmation.
- Model comparators: raw (receiver bandpassed), supplied DPDFNet-2 ONNX, original full RNNoise after 320 updates, earlier QSB-arm legacy/asymmetric +48 checkpoints, and **two new no-QSB** legacy/asymmetric +48 checkpoints. The **same frozen causal frequency-adaptive gain floor** is used for every RNNoise comparison.
- The two new full384 branches start from **the same 320-update model and AdamW state**, train 48 matched steps using 96 distinct training passages from the **existing 800 × 20-second train_nofade features**, learning rate 0.0003, batch 2, **untruncated 20-second BPTT**. Only the spectral training loss is changed. The noise training distribution already spans nominal −15 to +6 dB.
- The architecture has 2,884,769 parameters and custom non-native **8 kHz** spectral features. It is **not** a pretrained stock Xiph RNNoise model.
- ASR: supplied Faster-Whisper base.en, **beam 2**, no VAD or text carry-over; 8 kHz→16 kHz resampling. **WRR = 100(N−S−D)/N** is primary, **WER = 100(S+D+I)/N** is secondary. Main score drops the worst individual **WER** sample per processor/bucket and pools reference words across the other 7. Also retain all-eight and strictly paired same-raw-worst exclusions. Original no-QSB −10/−5/0 results are reused exactly; +5 and two new fine-tuned models scored anew.
- **224 total matched processor-clip ASR records**, 104 newly transcribed; audio hashes, source labels, full hypotheses, S/D/I and optimizer state are archived in the downloadable project research package.

## Primary WRR (%; higher better; own-worst-WER 7/8)

| SNR | Raw | DPDF | RN 320 | Legacy +48 with QSB training | Asymmetric +48 with QSB training | Legacy +48 no-QSB training | Asymmetric +48 no-QSB training |
|---:|---:|---:|---:|---:|---:|---:|---:|
| −10 dB | 3.3 | **8.6** | 3.4 | 5.0 | 4.2 | 4.1 | 6.6 |
| −5 dB | 19.3 | **35.6** | 22.7 | 26.4 | 25.0 | 22.8 | 28.1 |
| 0 dB | 60.2 | **68.2** | 64.6 | 64.1 | 65.1 | 64.6 | 65.6 |
| +5 dB | 82.8 | **86.0** | 83.9 | 83.9 | 83.1 | 83.6 | 83.7 |

## Secondary WER (%; lower better; own-worst-WER 7/8)

| SNR | Raw | DPDF | RN 320 | Legacy +48 QSB | Asymmetric +48 QSB | Legacy +48 no-QSB | Asymmetric +48 no-QSB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| −10 dB | 116.8 | 104.2 | **97.9** | 99.8 | 119.4 | 113.4 | 112.0 |
| −5 dB | 101.4 | **72.9** | 84.4 | 89.0 | 88.6 | 88.1 | 88.9 |
| 0 dB | 47.9 | **37.3** | 41.7 | 41.9 | 40.6 | 41.5 | 39.5 |
| +5 dB | 19.1 | **15.6** | 19.7 | 18.5 | 20.4 | 18.2 | 19.4 |

## All-eight WRR (%; no exclusion)

| SNR | Raw | DPDF | RN 320 | Legacy +48 no-QSB | Asymmetric +48 no-QSB |
|---:|---:|---:|---:|---:|---:|
| −10 dB | 4.8 | 8.6 | 5.9 | 6.2 | 5.9 |
| −5 dB | 18.2 | 33.4 | 21.4 | 23.4 | 26.8 |
| 0 dB | 58.7 | 65.4 | 61.8 | 61.8 | 62.3 |
| +5 dB | 81.0 | 84.6 | 81.7 | 81.4 | 82.1 |

## Strictly paired seven-speaker WRR (%; identical raw-worst sample excluded for every processor)

| SNR | Raw | DPDF | RN 320 | Legacy +48 no-QSB | Asymmetric +48 no-QSB |
|---:|---:|---:|---:|---:|---:|
| −10 dB | 3.3 | 8.6 | 3.4 | 4.1 | 3.4 |
| −5 dB | 19.3 | 34.9 | 22.7 | 24.8 | 28.1 |
| 0 dB | 60.2 | 67.2 | 62.4 | 62.7 | 62.6 |
| +5 dB | 82.8 | 86.0 | 82.5 | 83.6 | 83.1 |

## Paired all-eight WRR differences (pp, 5,000 speaker-cluster bootstrap resamples)

| SNR | Asymmetric no-QSB − Legacy no-QSB | Descriptive 95% interval | Asymmetric no-QSB − DPDF | Descriptive 95% interval |
|---:|---:|---:|---:|---:|
| −10 dB | −0.3 | [−3.8,+3.2] | −2.7 | [−8.8,+3.4] |
| −5 dB | +3.4 | [−1.9,+8.0] | −6.6 | [−13.1,−0.2] |
| 0 dB | +0.4 | [−3.3,+3.7] | −3.1 | [−9.5,+3.5] |
| +5 dB | +0.7 | [−2.8,+4.4] | −2.5 | [−4.9,0.0] |

Only eight development speaker clusters; intervals are exploratory, **not adjusted for multiple SNR tests**, and do not generalize to new HF signals. The per-processor trimmed headline can exaggerate differences because different worst-WER speakers are dropped; paired all-eight and same-speaker analyses are essential.

**Interpretation:** DPDFNet has the highest headline WRR at **all four SNRs**. New no-QSB asymmetric-loss training improves the own-worst-clipped WRR over the no-QSB legacy control at each SNR, but this is **not a consistent paired all-eight advantage** (e.g. −10 dB reverses to −0.3 pp). The largest paired gain is +3.4 pp at −5 dB, but its interval includes zero. No full RNNoise convergence, independent new-speaker confirmation, or production superiority has been demonstrated. The +5 dB result is useful evidence that DPDF still has a small recognition advantage on relatively strong signals.

**Operational status:** no changes to DPDFNet or the live receiver pipeline; 2 separately resumable no-QSB model+optimizer checkpoints saved. Stock pretrained native Xiph RNNoise not evaluated. All outcomes derived from deterministic Gaussian mixtures, not human-transcribed real radio reception.

See [the prospective protocol](NOQSB_4SNR_PROTOCOL.md), [prior loss pilot](ASYMMETRIC_LOSS_PILOT_8CLIPS.md), and [general ASR protocol](../../docs/ASR_EVALUATION_PROTOCOL.md).
