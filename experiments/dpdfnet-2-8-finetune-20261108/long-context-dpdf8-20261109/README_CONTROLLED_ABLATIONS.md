# SSB Speech Lab — DPDFNet-8 controlled continuation, 2026-11-09

These scripts extend the earlier long-context DPDFNet-8 experiment with **two one-variable ablations**, both branching from the immutable step-1 checkpoint. They do not modify DPDFNet-2, model 05, or production presets.

## Reproduce using the already prepared corpus

Run from the `dpdf8_longseq` experiment directory, with the parent recovery code, source ZIP, original ".pt" weights, and 8kHz ONNX models available as described in the earlier package:

```bash
python -m pytest -q tests
# One update, 4 seconds scored instead of 2; original loss retained
python train_horizon_ablation.py \
  --fork runs/long8_monitor_20261109/step0001_preserved.pt \
  --initial models/recovered8.pt --manifest data/manifest.json \
  --output runs/horizon4_from_step1_20261109 --threads 1
# Separate one-update branch: different magnitude-focused loss, original 2s scored
python train_loss_ablation.py \
  --fork runs/long8_monitor_20261109/step0001_preserved.pt \
  --initial models/recovered8.pt --manifest data/manifest.json \
  --output runs/loss_mag_from_step1_20261109 --threads 1

# Export weights into untouched upstream ONNX inference architecture
python patch_onnx.py --stock models/stock8.onnx \
  --checkpoint runs/horizon4_from_step1_20261109/step0002.pt \
  --output runs/horizon4_from_step1_20261109/step0002.onnx --profile dpdfnet8_8khz
python patch_onnx.py --stock models/stock8.onnx \
  --checkpoint runs/loss_mag_from_step1_20261109/step0002.pt \
  --output runs/loss_mag_from_step1_20261109/step0002.onnx --profile dpdfnet8_8khz
# Verify parity before running the full held-out ASR benchmark.
python verify_parity.py --blocks 8 --onnx runs/loss_mag_from_step1_20261109/step0002.onnx \
  --checkpoint runs/loss_mag_from_step1_20261109/step0002.pt
python evaluate_wrr.py --manifest eval/wrr_validation/evaluation_manifest.json \
  --onnx runs/loss_mag_from_step1_20261109/step0002.onnx --asr model_whisper \
  --output runs/validation_loss_mag_step0002
# Use compare_all_arms.py to obtain matched 5-model WRR results.
```

**Keep full and fixed-trim WRR side by side.** Checkpoint selection depends on weighted WRR, not training loss or WER/insertions. The sample has only eight validation speakers and is repeatedly reused; independent confirmation is essential before deployment. These are *2s or 4s scored windows in a continuous 30s context*, not 30-second backpropagation or direct end-to-end ASR optimization.

The detailed protocol and results are in `reports/DPDF8_CONTROLLED_ABLATIONS_20261109.md`.