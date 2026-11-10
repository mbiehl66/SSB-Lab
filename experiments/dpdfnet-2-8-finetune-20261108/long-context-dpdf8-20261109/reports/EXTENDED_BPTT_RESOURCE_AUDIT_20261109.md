# DPDFNet-8 temporal-gradient extension — execution audit

**Date: 2026-11-09. Status: implemented and tested; no successful 2-second-BPTT optimizer update in this restricted CPU environment.**

## What changed

- Preserved stock ONNX and experimental step-1 PyTorch optimizer checkpoint; DPDFNet-2 and model 05 untouched.
- 30-second audio context / one recurrent-state initialization per passage is unchanged.
- Added **true 200-frame (2-second) connected gradient** in the two-second training tail, versus previously detached 100-frame (1-second) chunks.
- Added non-reentrant PyTorch activation checkpoints that preserve gradients across recomputation segments and optional selective-prefix activation checkpointing to reduce recomputation.
- Gradient correctness was tested against uninterrupted recurrence using a known analytic toy model. All **38 tests passed** as of the final audit.
- Added optional CPU/CUDA/MPS selection with explicit errors instead of silent device fallback; GPU execution was **not** run or validated here.

## Training attempt outcomes

| Attempt | Configuration | Outcome |
|---|---|---|
| 1 | 200-frame connected BPTT, 20-frame checkpoint segments | exceeded 240-second CPU timeout; no optimizer checkpoint written |
| 2 | 200-frame connected BPTT, checkpoint the first 100 frames in two 50-frame groups | killed by the 4 GiB cgroup limit (process exit 137); no optimizer checkpoint written |

The Linux memory controller reports a **4,294,967,296-byte** hard ceiling. Failure occurred during training before the output checkpoint directory existed. This is **not** a successful second optimizer update or a model improvement.

## New validation cohort

Eight independently selected `dev-clean` speakers: **251, 422, 1272, 2428, 5338, 5895, 7976, 8842**, excluding all training, existing WRR validation and named prior DPDF ceiling-test speaker IDs. Exactly 40 audio conditions across five SNRs and four balanced noise families. All source utterance checksums, selected IDs, and WAV hashes are frozen in the manifest. The held-out `test-clean` corpus was not accessed.

The real-noise **source recordings** for validation remain the previously reserved solar/furnace validation files; the new cohort is independent in *speaker identity*, not independently recorded radio noise. The two synthetic noise families use new deterministic draws.

## Metrics

Primary checkpoint-selection metric: trimmed weighted WRR at SNR −10/−5/0/+5/+10 dB weighted **5/35/35/20/5%**, with exactly one fixed stock-selected worst clip dropped from all models at each SNR. Report untrimmed 40-case WRR, per-SNR results, WER, and insertion errors as diagnostics. No new model has passed this selection gate.

A full eight-speaker, 40-condition stock and step-1 WRR comparison completed. **Stock: 43.13% full weighted WRR / 46.35% trimmed WRR; step 1: 42.45% / 45.47%**. The step-1 trimmed difference **−0.89 pp**, 95% descriptive speaker-bootstrap interval **[−3.15,+1.34] pp**, did not pass checkpoint selection. This does not conclusively show that stock is better; it shows lack of independent replication of the earlier step-1 gain. Details in `FRESH_V2_FULL_COMPARISON_20261109.md`. The independent `test-clean` split remained untouched.

## Reproduction

From the same source tree:

```sh
python make_fresh_validation.py --dev-clean /path/to/dev-clean.tar.gz --training-manifest data/manifest.json --output eval/fresh_dev_clean_40
python train_true2s_bptt.py --fork runs/long8_monitor_20261109/snapshots/step0001.pt --initial models/recovered8.pt --manifest data/manifest.json --output runs/true2s_from_step1_20261109 --device cuda
bash run_fresh_v2.sh
```

**Do not assert GPU sufficiency without trying the target laptop's hardware.** GPU memory requirements have not been measured; the CPU runtime has insufficient memory for this particular 2-second-gradient configuration.