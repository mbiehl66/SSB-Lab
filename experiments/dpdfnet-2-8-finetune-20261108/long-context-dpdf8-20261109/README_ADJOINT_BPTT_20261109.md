# SSB Lab — full-network DPDFNet-8, memory-bounded exact 2-second BPTT

Date: November 9, 2026. **Research prototype, not a production enhancement model.**

## Verified outcomes

- A genuine DPDFNet-8 optimizer step has completed from the unmodified recovered stock checkpoint, using 30 seconds of causal context and a single connected gradient across the final **200 × 10 ms frames**. All 3,558,554 audio-path parameters were trainable; only the unused auxiliary SNR estimator was frozen.
- A reverse-recomputation formulation of the recurrent gradient kept maximum process RSS around **506 MiB**, versus previous graph-retaining attempts that exhausted the 4 GiB cgroup limit.
- Short real-model numerical test: the gradients of all 799 tensors agreed with ordinary full autograd within maximum absolute error **2.183e−11**.
- The resulting ONNX agrees with the PyTorch checkpoint over 180 frames (max output error **4.77e−6**; relative RMS **9.55e−7**).
- Full **40-case / eight-speaker / five-SNR** ASR validation: **stock 46.35% vs candidate 45.20% trimmed weighted WRR**, a **−1.15 percentage-point** change (95% exploratory speaker-bootstrap interval [−4.42, +2.32] pp). The trained model **failed the WRR advancement gate** and must not be deployed.
- **41 tests passed**. No independent `test-clean` checkpoint selection was performed.

## Reproduce the update

Use Python 3.11+ and install `torch numpy scipy soundfile librosa einops onnxruntime faster-whisper pytest`. You also need the original training SSB ZIPs and environmental-noise MP4s; the prepared individual training `.npy` files are not included in this archive. Reconstruct the corpus first, using `prepare_parallel.py` and the input archives, or reuse your existing `data/` directory with its hash-verified `manifest.json`. The frozen stock PyTorch weight recovery is included in `models/recovered8.pt`.

From this directory:

```bash
python -m pytest -q tests/test_adjoint_bptt.py tests/test_real_model_adjoint_parity.py
python train_adjoint_two_second.py \
  --pretrained models/recovered8.pt \
  --manifest data/manifest.json \
  --output runs/reproduced_adjoint_full_2s --trainable full
python patch_onnx.py --stock models/stock8.onnx \
  --checkpoint runs/reproduced_adjoint_full_2s/step0001.pt \
  --output runs/reproduced_adjoint_full_2s/step0001.onnx --profile dpdfnet8_8khz
python verify_parity.py --blocks 8 --frames 180 \
  --onnx runs/reproduced_adjoint_full_2s/step0001.onnx \
  --checkpoint runs/reproduced_adjoint_full_2s/step0001.pt
```

The recorded output was produced with one CPU thread, seed 20261109, AdamW 3e−6, one speaker-6367 mixture at −5.685 dB SNR. The original `models/recovered8.pt` and `models/stock8.onnx` must remain unchanged.

## Reproduce ASR

The package includes all 40 frozen validation WAVs and the matched stock and trained observations, but *not* the Faster-Whisper 141 MB model folder. Use the already supplied `wisper.zip` offline Whisper base.en model extracted to `model_whisper/`, or another byte-identical base.en deployment.

```bash
python evaluate_wrr.py \
  --manifest eval/fresh_dev_clean_40/evaluation_manifest.json \
  --onnx runs/adjoint_full_2s_stock_20261109/step0001.onnx \
  --asr model_whisper --output runs/adjoint_full_2s_stock_20261109/wrr_fresh40
python monitor_generalization.py \
  --stock runs/fresh_v2_stock \
  --candidate runs/adjoint_full_2s_stock_20261109/wrr_fresh40 \
  --output runs/adjoint_full_2s_stock_20261109/wrr_comparison.json
```

Evaluation uses suppression ceilings 15/15/20/30/30 dB at SNR −10/−5/0/+5/+10; weights 5/35/35/20/5%; one stock-defined lowest-WRR sample excluded identically per SNR bucket. **Full untrimmed WRR, WER, insertions, and each transcript are also preserved.**

The official model source is [CEVA-IP DPDFNet](https://github.com/ceva-ip/DPDFNet). Recovered PyTorch weights were reconstructed from the user's stock 8kHz ONNX. The 40-case `dev-clean` cohort has been used for prior WRR validation, so it is not a new independent confirmatory set. The reserved `test-clean` cohort is untouched.

See `reports/ADJOINT_CONNECTED_BPTT_20261109.md` for complete metrics and limitations.