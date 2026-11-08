# No-QSB four-SNR RNNoise development protocol (2026-11-08)

**Current scope**: the next phase of custom-8 kHz full384 RNNoise research drops simulated QSB from **primary training and evaluation**, while preserving all prior QSB studies and artifacts intact as archived secondary robustness evidence. This is an **experimental protocol change**, not an operational DSP setting and not a claim that constant SNR fully represents HF fading.

## Primary evaluation design

- **Input SNR grid:** −10, −5, 0, **+5 dB**; **QSB off** throughout the primary comparison.
- **Eight speaker-disjoint test passages per SNR** (32 unique acoustic input clips per processor), with a common noise waveform and speech passage across all processing methods. The +5 dB cases use the **same eight development speakers and noise seeds** as the pre-existing −10/−5/0-dB no-QSB evaluation; these are **not a new independent confirmation set**.
- **Primary WRR** = 100 × (N−S−D)/N, with WER = 100 × (S+D+I)/N reported alongside it to detect insertion bursts. Faster-Whisper base.en, beam **2**, no VAD, temperature 0, no carry-over, explicit 8→16-kHz ASR resampling.
- Report all eight, each-model highest-WER excluded seven, and strictly paired seven (the same raw-worst speaker removed for every processor). Do not compare trimmed scores with different excluded speakers as if strictly paired.
- Benchmark raw (after the matched receiver bandpass), supplied DPDFNet-2 ONNX, original 320-update full RNNoise, and original and newly trained equal-step legacy/asymmetric loss controls; apply the **same previously frozen adaptive floor** to every RNNoise model. The stock pretrained native Xiph RNNoise comparator remains missing and **must not be mislabeled as the random-initialized full model**.

## Training change

Use the already generated **train_nofade** 800 × 20.03-s feature arrays (and **val_nofade** 96 passages). These contain non-faded speech and Gaussian noise; `train_qsb` and `val_qsb` are excluded from this phase. The training SNR distribution is the original continuous −15…+6 dB, which already covers +5 dB; adding +5 to the **evaluation** grid does not retroactively change the training distribution.

The two controlled new fine-tuning branches start from the **same 320-update model and AdamW optimizer**; retain 20-second untruncated backpropagation, LR 0.0003, batch size 2, deterministic training order. Only the loss changes between branches. Keep distinct checkpoints with `training_data=train_nofade` and `QSB_GRID=[0]`, including optimizer state and provenance.

## Workload and interpretation

Changing 3 SNR × 2 QSB buckets to 4 SNR × 1 no-QSB buckets reduces the evaluation workload **from 48 to 32 clips per processor (33.3%)**. For fixed number of training passages, dropping fading **does not by itself halve the per-update compute**; it eliminates the QSB train/validation arm and simplifies the experiment.

No claim of superiority should be drawn without a matched full ASR comparison, with WER insertions monitored and untouched new-speaker confirmation. Previous QSB research remains relevant for eventual live-radio fading recovery.

Sources: [prior loss ablation](ASYMMETRIC_LOSS_PILOT_8CLIPS.md); [adaptive gain-floor confirmation](ADAPTIVE_FLOOR_CONFIRMATION_8CLIPS.md); [project ASR protocol](../../docs/ASR_EVALUATION_PROTOCOL.md).
