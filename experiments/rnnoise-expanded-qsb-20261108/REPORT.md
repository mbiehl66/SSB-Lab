> **RETRACTED — METHOD INVALID FOR THE RESEARCH QUESTION (2026-11-08).** This experiment trained on ~2-second independent sequences and reset all GRU states at sequence boundaries, despite the previously identified requirement to study several seconds of continuous settling and multi-second QSB. Its WER tables are historical diagnostics only and **must not be used to infer whether extended RNNoise training or QSB augmentation is effective**. The beam=1 and beam=5 rankings and earlier conclusions are withdrawn. A corrected 20-second-stateful training and beam=2 evaluation must supersede it.

# Expanded SSB RNNoise-topology training with QSB — 2026-11-08

**Status:** Experiment and speaker-disjoint WER study completed. This is a **custom 8 kHz RNNoise-topology prototype, not a native Xiph RNNoise checkpoint**. The original 48 kHz native Xiph feature generator and exporter were not available in this execution environment. Do not put these 8 kHz PyTorch checkpoints in the live SSB app as if they were native RNNoise weights.

## Design

- 2 convolutional layers, 3 GRUs, 32 spectral gain bands, VAD head; **95,841 parameters**. Custom 65-dimensional input feature analysis, 8 kHz, 20 ms STFT, 10 ms hop, 0.10 gain floor.
- Comparisons: 1,600 × 2.04 s no-QSB training; 5,000 × 2.04 s no-QSB; and 5,000 × 2.04 s with QSB applied to **34.82%** of sequences.
- Training examples drawn from 400 clean LibriSpeech utterances (~87.8 min of unique speech) on 32 train speakers, plus 100 validation utterances from 8 different speakers. All models trained ten epochs from scratch using onset-weighted target losses.
- Gaussian noise and speech bandlimited 280–3100 Hz. Training nominal SNR −15 to +6 dB; test nominal SNR −10, −5, 0 dB. Test noises and QSB shapes fixed for each speaker across model comparisons.
- QSB: slow (partial or full) smoothly tapered **speech-only** fades of about 3–14 dB, sometimes deeper, while receiver noise remains independent.
- Test: 12 previously unseen LibriSpeech test-clean speakers, **335 words per SNR/fading condition**; no speaker overlap with training/validation. One complete utterance per speaker.
- Primary evaluation: Faster-Whisper base.en CPU int8, beam size 1, language en, no VAD, no context carryover, 8 kHz audio **resampled to 16 kHz before ASR**. Retain substitutions, deletions, insertions, and per-clip hypotheses. DPDF comparison uses the user-provided 8 kHz DPDFNet-2 ONNX weights, **not a verified model-05 continuity variant**.

## Held-out WER (%); 335 reference words in each cell

| Nominal SNR | Test QSB | Raw | Small 1600 | No-QSB 5000 | QSB 5000 | DPDFNet-2 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 dB | No | 135.22 | 152.54 | 106.57 | 179.10 | **95.52** |
| −10 dB | Yes | 108.06 | 108.36 | 102.69 | 153.73 | **96.42** |
| −5 dB | No | 87.16 | 130.15 | 88.66 | 92.24 | **79.10** |
| −5 dB | Yes | 96.42 | 116.72 | **86.87** | **86.87** | 125.67 |
| 0 dB | No | 58.21 | 63.28 | 62.99 | 62.69 | **54.33** |
| 0 dB | Yes | 107.16 | 77.91 | 77.01 | 136.42 | **61.79** |

**Beam-1 interpretation:** More examples decreased no-QSB feature-validation loss (best 0.35508 → 0.32245) and improved several low-SNR WER comparisons but did not consistently improve at 0 dB or beat DPDFNet overall. The QSB-trained variant had no demonstrated systematic WER advantage. One 0 dB QSB-trained clip generated **199 ASR insertions**, inflating pooled WER. DPDF's −5 dB QSB score likewise included one 150-insertion event. These are ASR decoder instability diagnostics, not measurements of 150–199 audible errors. A speaker-cluster bootstrap (12 independent test speakers, 3,000 resamples) gave intervals spanning zero for each QSB-trained versus no-QSB-trained contrast.

The full experimental package (source scripts, selected PyTorch weights, 72 test-mixture metadata rows, all 360 beam-1 transcripts, error decompositions, confidence intervals, and 22.6 s listening comparisons) was delivered in the corresponding ChatGPT project conversation, not stored in GitHub because the repository intentionally excludes model binaries and large audio data.

**Operational decision:** Keep native DPDFNet-2 as the current leading research baseline. Do not replace its live model with these experimental RNNoise-topology weights. The result does **not** settle whether properly extending training of *native* 48 kHz Xiph RNNoise would help; the two use different feature front ends.

Source: [Xiph RNNoise PyTorch topology](https://github.com/xiph/rnnoise/blob/main/torch/rnnoise/rnnoise.py); [RNNoise project](https://github.com/xiph/rnnoise).

## ASR-decoding sensitivity: independent beam-5 evaluation

The same 12 test speakers and acoustics were rescored with beam=5 at 0 and −5 dB (both fading states), without VAD or context carryover. The original 8 kHz waveforms were explicitly resampled to 16 kHz for ASR.

| SNR | Test QSB | Raw | Small 1600 | No-QSB 5000 | QSB 5000 | DPDFNet |
|---:|:---:|---:|---:|---:|---:|---:|
| −5 dB | No | 129.25 | 134.03 | **91.94** | 126.57 | 107.76 |
| −5 dB | Yes | 147.76 | 105.67 | 126.27 | **91.04** | 130.15 |
| 0 dB | No | 59.40 | 77.31 | 82.39 | 59.10 | **57.01** |
| 0 dB | Yes | 95.22 | 89.25 | 71.04 | 74.33 | **66.27** |

**Key qualification:** The exact processor ranking is sensitive to ASR decoding. At −5 dB with fading, beam 5 favors the QSB-trained network whereas beam 1 tied the two expanded networks. That beam-5 QSB advantage over the unfaded-trained network is −35.22 percentage points but has a speaker-bootstrap 95% interval of [−112.47,+7.47] pp (12 clusters), including zero. The models' propensity for extreme repeated-word insertions makes it unsafe to infer human intelligibility from these pooled WER values. At 0 dB, the supplied DPDFNet-2 still wins both fading conditions under both tested decoders.

**Conclusion unchanged:** Additional mixture exposure improves some low-SNR results in this particular custom-feature RNNoise-topology model; QSB-specific training has no consistent demonstrated advantage, and these weights are not suitable for replacing native RNNoise or DPDFNet in the live app. The full 8 kHz experimental code, per-condition transcripts, histories and trained checkpoint files are in the conversation's downloadable artifact archive.
