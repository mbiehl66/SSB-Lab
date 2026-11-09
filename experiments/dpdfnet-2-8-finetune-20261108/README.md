# SSB Speech Lab: DPDFNet-2 versus DPDFNet-8 fine-tuning

**Status: the complete 1,664-utterance corpus and 40 new held-out final test clips were prepared and audited; validation now includes 40 clips at five SNRs. Pretrained checkpoints have not been fine-tuned in this environment.** Do not label the resulting untrained package or the current stock ONNX weights as a newly trained model.

This project fine-tunes **CEVA's actual 8-kHz PyTorch DPDFNet-2 and DPDFNet-8 architectures** (2 and 8 DPRNN blocks). It does **not** create an unrelated spectrogram model and call it DPDFNet. Both runs use the same speaker/noise splits and the same data-generation seeds. Starting checkpoints must be downloaded from the publisher: https://huggingface.co/Ceva-IP/DPDFNet/tree/main/checkpoints. Official PyTorch architecture: https://github.com/ceva-ip/DPDFNet .

## Automated execution on a Mac/Linux laptop

Place the two `SSB_train_opus_part_*.zip` archives and four solar/furnace MP4 recordings in a single folder, e.g. `/path/to/SSB_inputs`. Optionally place `test-clean.tar.gz` in the same folder for evaluation, or extract the supplied separate 40-clip evaluation archive into `evaluation/` next to the scripts. Then run from the kit folder:

```bash
SOURCE_ROOT="/path/to/SSB_inputs" bash run_laptop.sh
```

This executes both trainings, validates and exports both best checkpoints to ONNX, and (when `test-clean.tar.gz` or the prepared 40-clip evaluation archive is present) uses the 40 held-out clips, raw/stock/fine-tuned matched enhanced audio, S/D/I + WER/WRR reports, paired descriptive speaker bootstraps, and measured ONNX inference RTF. Running twice resumes from `last.pt` where compatible. This script requires Internet on the laptop and enough local disk/RAM/CPU. Full-laptop execution was not possible in the present ChatGPT runtime. Do not compare checkpoints until official exporter parity validation succeeds.

Optional control environment variables: `EPOCHS` (default 10), `CHUNK_SECONDS` (default 2.0 s), `BATCH` (default 2), `THREADS` (default 4), `DEVICE` (default cpu, or cuda/mps), `ASR_MODEL` (default base.en), `REBUILD_DATA=1` to regenerate source audio. For memory-constrained machines reduce `BATCH` to 1. The official streaming ONNX exporter is configured for validation (no `--skip-validation`).

The full data-preparation audit is in [`AUDIT_20261108.md`](AUDIT_20261108.md). See also `compare_asr.py`, `predict_onnx.py`, and `export_checkpoints.py`.

## Quick start (Mac/Linux laptop)

```bash
# Python 3.11+ and ffmpeg must be installed; on macOS, brew install ffmpeg
python3 -m venv .venv
source .venv/bin/activate
pip install torch numpy scipy pytest soundfile einops huggingface_hub onnx onnxruntime
# Clone upstream to preserve the correct architecture and exporter.
git clone https://github.com/ceva-ip/DPDFNet.git vendor/DPDFNet
# Preferred: pin the exact upstream Git SHA in an archival copy for reproducibility.
# Download real PyTorch checkpoints, NOT just the ONNX inference models.
hf download Ceva-IP/DPDFNet --include 'checkpoints/dpdfnet2_8khz.pth' 'checkpoints/dpdfnet8_8khz.pth' --local-dir vendor/DPDFNet/model_zoo
# Place the 2 Opus ZIPs and the 4 environmental MP4 noise recordings in INPUT_ROOT.
python prepare.py --source-root INPUT_ROOT --output data
pytest -q tests
# Optional very short CPU smoke test before both full runs:
python train.py --blocks 2 --official-repo vendor/DPDFNet --pretrained vendor/DPDFNet/model_zoo/checkpoints/dpdfnet2_8khz.pth --epochs 1 --train-passages 2 --val-passages 2 --chunk-seconds 1
# Real fine-tuning: both models, matched seeds/data, separate checkpoints.
python train.py --blocks 2 --official-repo vendor/DPDFNet --pretrained vendor/DPDFNet/model_zoo/checkpoints/dpdfnet2_8khz.pth --epochs 10
python train.py --blocks 8 --official-repo vendor/DPDFNet --pretrained vendor/DPDFNet/model_zoo/checkpoints/dpdfnet8_8khz.pth --epochs 10
```

For CUDA specify `--device cuda`; `--device mps` on Apple Silicon is *experimental* (native complex STFT and model operations may lack MPS support). CPU is the compatible fallback. `--resume results/dpdfnet2_8khz/last.pt` restarts a matching interrupted run. **Pre-trained model loading uses strict shape/key validation**: do not silently fine-tune randomly initialized weights if the checkpoint is missing or incompatible.

## Held-out ASR test preparation

```bash
# Generate 40 genuinely new, matched acoustic test files: 8 held-out speakers × 5 SNRs.
python make_evaluation.py --test-tar INPUT_ROOT/test-clean.tar.gz --output evaluation
# After applying the *same* enhancement chain to each file, preserving every WAV stem:
#   evaluation/                     = raw baseline (the input as saved)
#   evaluation/enhanced_dpdf2/      = model-2 result WAVs (identical basenames)
#   evaluation/enhanced_dpdf8/      = model-8 result WAVs (identical basenames)
# The enhancement step is deliberately NOT guessed: use official DPDFNet model
# inference after validating your fine-tuned checkpoint and ONNX conversion.
python score_asr.py --manifest evaluation/evaluation_manifest.json --audio-dir evaluation --output results/asr_raw --model-path path/to/faster-whisper-base.en
python score_asr.py --manifest evaluation/evaluation_manifest.json --audio-dir evaluation/enhanced_dpdf2 --output results/asr_dpdf2 --model-path path/to/faster-whisper-base.en
python score_asr.py --manifest evaluation/evaluation_manifest.json --audio-dir evaluation/enhanced_dpdf8 --output results/asr_dpdf8 --model-path path/to/faster-whisper-base.en
```

The scorer refuses to silently skip missing prediction WAVs. It reports substitutions, deletions and insertions and both WER and WRR per SNR. **An independent confirmation set is never used for hyperparameter selection**; first verify generated clean clips, checkpoint loading and converted ONNX parity on development data.

## Protocol and limitations

* Dataset: 32 train and 8 validation speakers from the supplied two Opus archives (using the exact 20261107 seed-based split from RNNoise), dev/test-clean completely withheld. The transcript archive is not needed for enhancement fine-tuning but required for external ASR assessment.
* The four supplied ambient recordings: solar 1a / furnace 1 for training, solar 2a / furnace 2a for validation. Gaussian and colored bandlimited noise augmentation is produced with deterministic random seeds. **The validation noise recordings are much too short for a conclusive generalization claim.** More genuinely independent receive noise is strongly desirable.
* 8 kHz, bandpass 280–3100 Hz. SNR mixture range −15 through +6 dB (the +10 dB validation case is a generalization check, not a training target); no synthesized QSB in the primary run (the project changed the RNNoise primary protocol on 8 Nov 2026). Noise is *not* subtracted from the clean target. No dry-signal mixing.
* For each nominal 20.03 s generated passage, the default laptop training window is a **random 2.0 s crop**, because full backpropagation through 20 s of DPDFNet-8 is much more memory intensive than RNNoise. Use `--chunk-seconds 20.03` to request full-passage backpropagation on a machine with enough memory. This is a justified computational deviation from the RNNoise regimen and must not be described as identical BPTT.
* Same training steps, initial seed, learning rate (AdamW 0.0003), loss weighting, 800 train and 96 validation examples per epoch. Validation mixtures remain fixed across epochs. The model checkpoint is selected on **weighted validation WRR** (not test-set scores); acoustic loss is logged and used for gradient updates.
* Loss: waveform L1 with an explicit speech-onset preservation weight and 600–3100 Hz spectrogram emphasis. **This is a new DPDFNet fine-tuning objective**, not a claim to reproduce the original model's undisclosed training loss. Test for improvement over the stock checkpoint before deployment.
* **Still required after training:** strict paired 8+ unseen test-clean speakers × −10, −5, 0, +5, +10 dB, raw/stock DPDF-2/stock DPDF-8/fine-tuned-2/fine-tuned-8/reference model 05, Whisper base.en beam 2 VAD disabled, WRR and WER (including S/D/I) independently by SNR, plus 1-minute real-radio listening tests and CPU real-time-factor measurements. Do not designate a winner from training loss alone. Existing optimized continuity-trained DPDF-2 model 05 is not overwritten.
* Official upstream **PyTorch** model and its **ONNX streaming** exporter are different modules. Before importing an exported fine-tuned ONNX model into the live application, run the official converter (`onnx_model/export_dpdfnet_8khz_to_onnx.py`) and perform runtime numerical parity and streaming state-reset tests. The trainer saves `{'state_dict': ...}` so that the converter may require extraction of its `state_dict` to a plain `.pth` file.

## Current environment

This ChatGPT runtime exposes CPU-only PyTorch but not the official trainable DPDFNet code or two publisher `.pth` checkpoints locally; it has only the supplied **stock DPDFNet-2 8-kHz ONNX**. All 1,664 utterances and 40 held-out clips were prepared; 23 automated tests pass. Consequently, **neither full network has been fine-tuned here**. Full training must be executed on a machine with the official dependencies and checkpoints.


## Checkpoint-selection objective revised 8 Nov 2026

Primary measure **WRR = 100×(N−S−D)/N**, selecting best checkpoint by the weighted validation mean. Prespecified weights: **−10: 5%; −5: 35%; 0: 35%; +5: 20%; +10: 5%**. WER and separate S/D/I remain mandatory secondary diagnostics; select lower WER only for exact WRR ties. Validation has 8 independent speakers × 5 SNRs = 40 fixed cases. No final-test data may be used for checkpoint selection. 

The prespecified maximum post-model attenuation ceilings are 15 dB (−10, −5), 20 dB (0), and 30 dB (+5, +10). These are **maximum suppression limits**, not prescriptions to apply suppression at its maximum; both capped and uncapped model outputs must be compared. The −10 and +10 ceilings are *provisional extrapolations*. The −5 and 0 dB historical settings have been tested in small white/colored-noise experiments and should not be declared universal or automatically optimal. There is no verified live SNR estimator.

**Execution status:** This ChatGPT compute session does not have either trainable 8-kHz CEVA PyTorch checkpoint, the upstream PyTorch source checkout, or outbound Hugging Face access, so it cannot execute fine-tuning here. Never substitute the stock ONNX inference weights or random initialization for a pretrained `.pth`. Run `bash run_laptop.sh` from a network-enabled laptop with the supplied input corpus to train both architectures. At 800 examples/epoch and batch size 2, 3 epochs correspond to 1,200 optimizer steps per model (the user-requested first 1,000-step milestone); each epoch is logged.