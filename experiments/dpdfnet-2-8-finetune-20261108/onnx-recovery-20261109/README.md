# SSB Speech Lab — DPDFNet-2/8 ONNX recovery and genuine training experiment

**2026-11-09.** This archive contains the *actual* user-supplied 8 kHz DPDFNet-2 and DPDFNet-8 pretrained ONNX models, differentiable PyTorch streaming models reconstructed from their initializer tensors, verified experimental training checkpoints, and numerically matched re-exported ONNX graphs. This is **not** the publisher's original PyTorch training checkpoint and **not** a validated new SSB model.

## What was done

1. Parsed both original ONNX graphs and reconstructed named weights, grouped-linears, bidirectional GRUs and fused Conv/BatchNorm parameters into the matching official CEVA streaming-PyTorch architecture (`DPDFNet-main/onnx_model`). Only five deterministic frontend buffers and two **unused auxiliary SNR-head tensors** were not exportable; no audio-path neural weights were left randomly initialized. The head is frozen for training.
2. Matched PyTorch output against ONNX on **180 consecutive real-radio validation frames** each. Original stock model: model 2 relative RMS error `2.7521455e-7` and max absolute error `8.34465e-7`; model 8 relative RMS error `5.5314484e-7` and max absolute error `1.3113022e-6`. All are far below audio precision. Streaming state also matched within `7.7e-6`.
3. Converted all **1,664 supplied training-audio utterances**: 1,333 train and 331 validation. Training is from LibriSpeech train-clean-subset only; other datasets remain untouched. Training and validation have disjoint speakers and environmental-noise sources.
4. Trained with genuinely backpropagated optimizer updates on full-corpus mixtures: **20 updates for DPDFNet-2 and 10 for DPDFNet-8**, LR `3e-5`, STFT magnitude/complex loss, weak-speech and onset weighting, 24 × 10 ms windows. Gradients finite. DPDFNet-8 has the original optimizer checkpoint after step 10; the DPDFNet-2 step-20 audio weights were recovered exactly from the archived step-20 ONNX but its original optimizer state was overwritten, so its continuation will restart AdamW momentum at step 21 (clearly marked in the checkpoint). The small 24-frame truncation is an experimental CPU-memory accommodation and **does not replicate** the previous full-20-second RNNoise training procedure. These are early-stage experimental weights, not 1,000-step completion.
5. Patched trained weights back into both original ONNX computation graphs without rearchitecting the models. Trained DPDF-2 relative RMS error to its PyTorch counterpart (180 frames) was `1.1447479e-6`, max abs `1.1920929e-6`; trained DPDF-8 relative RMS error `1.1583231e-6`, max abs `1.013279e-6`. The **DPDFNet-8 original had incorrect ONNX metadata profile `dpdfnet2_8khz`**; the experimental output metadata is corrected to `dpdfnet8_8khz`.

## Primary outcome — WRR, one-speaker diagnostic only

This is **one speaker with 78 reference words per SNR** from the speaker-disjoint development-validation cohort; not the required independent eight-speaker confirmation and not a checkpoint-selection basis. Local Faster-Whisper `base.en`, beam 2, VAD disabled, initial 4s noise-only preroll excluded, identical input across processors. All DPDF outputs use the *existing project post-model STFT maximum-attenuation ceilings* 15 dB at −10 and −5 dB, 20 dB at 0 dB, 30 dB at +5 and +10 dB. The −10 and +10 profiles are extrapolations.

| Method | WRR −10 | WRR −5 | WRR 0 | WRR +5 | WRR +10 | weighted WRR |
|---|---:|---:|---:|---:|---:|---:|
| Raw | 0.00 | 11.54 | 0.00 | 83.33 | 91.03 | **25.26** |
| Stock DPDFNet-2 | 8.97 | 24.36 | 74.36 | 92.31 | 93.59 | **58.14** |
| 20-update DPDFNet-2 | 3.85 | 37.18 | 78.21 | 92.31 | 94.87 | **63.78** |
| Stock DPDFNet-8 | 11.54 | 28.21 | 76.92 | 92.31 | 94.87 | **60.58** |
| 10-update DPDFNet-8 | 6.41 | 44.87 | 76.92 | 92.31 | 94.87 | **66.15** |

Weights: **−10: 5%, −5: 35%, 0: 35%, +5: 20%, +10: 5%.** High −10-dB insertions are a severe caveat: trained DPDF-2 generated **145 insertions** and trained DPDF-8 also **145** on 78 reference words, versus 5 for stock DPDF-2 and 108 for stock DPDF-8. Insertions are not counted against WRR but are counted in WER: hence report BOTH metrics and S/D/I. Per-clip hypotheses are retained in `reports/pilot/`.

## Continue training toward 1,000 *optimizer updates*

Requirements: Python 3.11+; `torch`, `numpy`, `scipy`, `soundfile`, `einops`, `librosa`, `onnxruntime`, `faster-whisper`; `ffmpeg`. Extract the project files and use the **same six source archives/MP4s** from earlier conversations, all in a single folder. The embedded code uses the **streaming CEVA model**, not the older offline-waveform trainer, and the models are **not** directly interchangeable.

```bash
# From the kit root
python -m pip install torch numpy scipy soundfile librosa einops onnxruntime faster-whisper pytest
SSB_INPUT_ROOT=/path/to/original-archives SSB_DATA_ROOT=./data python prepare_parallel.py

# These commands continue the exact audio weights at 20 and 10 updates; DPDFNet-2 restarts optimizer momentum at step 21 because the original optimizer state was overwritten, while DPDFNet-8 resumes its saved optimizer state.
python train_stream.py --blocks 2 --initial models/recovered2.pt --manifest data/manifest.json --output runs/dpdf2 --frames 24 --steps 1000 --resume runs/dpdf2/last.pt
python train_stream.py --blocks 8 --initial models/recovered8.pt --manifest data/manifest.json --output runs/dpdf8 --frames 24 --steps 1000 --resume runs/dpdf8/last.pt

# Rebuild trained ONNX without modifying the original model graphs.
python patch_onnx.py --stock models/stock2.onnx --checkpoint runs/dpdf2/last.pt --output runs/dpdf2/current.onnx --profile dpdfnet2_8khz
python patch_onnx.py --stock models/stock8.onnx --checkpoint runs/dpdf8/last.pt --output runs/dpdf8/current.onnx --profile dpdfnet8_8khz
```

This 24-frame CPU configuration is a proof of trainability, *not* a final temporal training protocol. For scientifically adequate long-sequence recurrent adaptation, design and test a longer streaming/truncated-BPTT run separately before treating 1,000 such updates as an adequate training regimen. Resuming with different frame lengths requires a fresh experiment from the recovered stock initialization, not the existing optimizer state.

## Evaluate **WRR as primary** — complete eight-speaker validation

Use the user's existing `SSB_DPDFNet_WRR_Validation40_5SNR.zip` and `wisper.zip` (local Whisper model), extracted into the kit as `wrr_validation/` and `asr_base_en/` respectively. Then run for each stock or experimental `.onnx`:

```bash
python evaluate_wrr.py --manifest wrr_validation/evaluation_manifest.json --asr asr_base_en --onnx runs/dpdf2/current.onnx --output scores/dpdf2
python evaluate_wrr.py --manifest wrr_validation/evaluation_manifest.json --asr asr_base_en --onnx runs/dpdf8/current.onnx --output scores/dpdf8
```

This scorer writes atomic per-clip observation JSONs with **N/S/D/I, WRR, WER, full transcripts**, SNR-bucket scores and the prespecified weighted WRR. It **refuses to designate a partial speaker set as eligible for checkpoint selection**. To score the raw baseline omit `--onnx`. Evaluate stock models under the same ceilings and only then compare. The final 40-clip **test-clean** archive must remain unseen until checkpoint selection is frozen.

**Critical:** Do not update live SSB-Lab application presets on the basis of the one-speaker pilot. Do not replace the continuity-trained model 05. WER and listener checks for weakened onsets/consonants remain essential. The inference maximum-attenuation ceiling is a post-model STFT magnitude floor, not a weight restriction or a dry-signal blend. Live use requires independently validated SNR estimation; the benchmark's oracle SNR is not a live adaptive controller.

## Reproduction / verification

- Source architecture: [CEVA-IP DPDFNet](https://github.com/ceva-ip/DPDFNet), Apache 2.0; original ZIP supplied by user.
- `inspect_proto.py`, `recover.py`, `patch_onnx.py`: minimal ONNX protobuf extraction and bidirectional native-weight conversion without the `onnx` Python package.
- `verify_parity.py`: compare ONNX and PyTorch output over real audio frames (hard failure on mismatch).
- `train_stream.py`: true differentiable and resumable training; **not** the offline-waveform `train.py` from v4.
- `prepare_parallel.py` plus `prepare.py`: resumable deterministic original-source audio preparation.
- `reports/pilot/*.json`: raw and processed ASR observations on one validation speaker.
- `reports/provenance.json`: hashes, step counts and audit outcome.