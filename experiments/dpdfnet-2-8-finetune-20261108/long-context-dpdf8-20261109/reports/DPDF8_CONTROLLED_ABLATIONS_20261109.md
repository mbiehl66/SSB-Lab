# DPDFNet-8 controlled training ablations — final WRR report

**Completed:** 2026-11-09. **Decision:** retain preserved step 1. No step-2 variant advanced. No production checkpoint changed.

## Objective and protocol

The primary endpoint is weighted word recognition rate (WRR), computed as 100 × (N−S−D)/N. The SNR weights are **5%, 35%, 35%, 20%, 5%** at **−10, −5, 0, +5, +10 dB** respectively. WER and insertions are diagnostic and do not veto a WRR improvement.

Eight held-out validation speakers, five SNR buckets (40 matched recordings), Whisper base.en beam 2 with VAD disabled. The first 4 s of settling noise is excluded from ASR. All methods use the same fixed post-model suppression ceilings of 15/15/20/30/30 dB (−10/+10 provisional).

For each SNR, remove exactly one worst-WRR **stock** recording from all models; five fixed stock-only exclusions yield 35 primary cases, seven per SNR. Full 40-case results are retained. This exclusion is not chosen based on candidate performance.

## Controlled training treatments

- Every step-2 variant starts from the same preserved step-1 **model parameters and AdamW optimizer state**, uses the same deterministic 30-second passage (training speaker 78, mixture SNR −1.6044 dB), and takes **one optimizer update** at learning rate 3e−6.
- **Original step 2:** original phase-sensitive complex + magnitude loss, final 2 s scored, two 1-s TBPTT windows.
- **Four-second scored-tail step 2:** same original loss, final 4 s scored in four 1-s TBPTT windows. Acoustic recurrent state is carried across the entire 30-s passage. *Maximum temporal backpropagation reach remains 1 s*: this is increased coverage, not uninterrupted 4-s/30-s backpropagation.
- **Magnitude-focused loss step 2:** original final 2 s scored, same 1-s TBPTT, modified magnitude/log-magnitude + reduced complex-phase penalty. This is an acoustic surrogate hypothesis, **not a differentiable WRR loss**.
- The numerical training losses from the three arms must not be compared as if they were the same objective or sample coverage.

## Complete held-out results

| Model | Full weighted WRR | Trimmed weighted WRR | Δ trimmed vs stock | Δ trimmed vs step 1 | 95% speaker-bootstrap CI for Δ vs stock |
|---|---:|---:|---:|---:|---|
| Stock DPDFNet-8 | 46.60% | 49.72% | — | — | — |
| Preserved step 1 | 47.71% | 50.33% | +0.61 pp | — | [-0.57, +1.78] pp |
| Step 2, 2-second scored tail | 45.77% | 48.53% | -1.19 pp | -1.80 pp | [-2.67, +0.18] pp |
| Step 2, 4-second scored tail | 46.27% | 49.10% | -0.62 pp | -1.23 pp | [-1.57, +0.40] pp |
| Step 2, magnitude-focused loss | 46.21% | 49.18% | -0.53 pp | -1.15 pp | [-1.59, +0.51] pp |

### Trimmed WRR by SNR (7 matched clips each)

| SNR | Stock | Step 1 | Step 2 (original) | Step 2 (4-s scored) | Step 2 (magnitude loss) |
|---:|---:|---:|---:|---:|---:|
| -10 dB | 4.50% | 7.16% | 3.89% | 3.48% | 4.70% |
| -5 dB | 24.90% | 25.93% | 22.82% | 23.03% | 23.65% |
| +0 dB | 58.85% | 59.28% | 58.64% | 59.28% | 59.06% |
| +5 dB | 78.70% | 79.11% | 77.28% | 78.70% | 78.09% |
| +10 dB | 88.84% | 86.61% | 87.42% | 87.63% | 87.63% |

### Frozen exclusions

| SNR | Excluded speaker | Stock WRR on excluded recording |
|---:|---|---:|
| -10 dB | 2159 | 0.00% |
| -5 dB | 60 | 5.97% |
| +0 dB | 8312 | 30.00% |
| +5 dB | 3374 | 44.64% |
| +10 dB | 3374 | 66.07% |

## Numerical training integrity

- Four-second scored-tail arm: 30.00 s episode, 3,001 frames of recurrent context, 400 frames scored across four 100-frame TBPTT windows, finite loss `0.000760212475` and gradient norm `0.001325422898`. Saved independently; ONNX/PyTorch 180-frame parity relative RMS `9.75e−7`, max absolute difference `2.21e−6`.
- Magnitude-loss arm: 30.00 s episode, 3,001 recurrent frames, 200 scored in two 100-frame TBPTT windows, finite loss `0.000648344707` and gradient norm `0.001724033267`. Saved independently; ONNX/PyTorch parity relative RMS `8.13e−7`, max absolute difference `2.15e−6`.
- Both arms ran with unchanged training mixture, source weights, optimizer moments, 3e−6 learning rate, five-SNR sampling distribution, and training/validation speaker separation. **32 automated tests passed.**

## Interpretation

The four-second-scored arm gains +0.57 pp trimmed WRR over the rejected original step 2, and the magnitude-loss arm gains +0.65 pp over original step 2. **Neither exceeds the preserved step-1 checkpoint**; both are slightly below the unchanged stock model. On this dataset, neither tested change solves early-stage WRR deterioration.

This result does **not** prove memorization or eliminate the possibility of improved training methods. There are only eight repeatedly reused validation speakers (16 distinct utterances across five SNRs); repeated comparison itself creates model-selection overfitting risk. Environmental noise conditions are limited, and independent real-receiver listening data were not assessed for the new models.

**Decision:** stop the two ablation continuations, retain step 1 as leading experimental checkpoint (not production), preserve the unmodified stock model, DPDFNet-2, and continuity-trained model 05. Before evaluating additional loss variants on these speakers, design a distinct validation cohort or use a clearly predeclared final comparison on an untouched independent corpus. WRR remains the sole checkpoint gate.

## Reproducibility

- Source scripts: `train_horizon_ablation.py`, `train_loss_ablation.py`, `train_long8.py`, `compare_all_arms.py`, `monitor_generalization.py`, `evaluate_wrr.py`.
- Machine-readable report: `reports/DPDF8_CONTROLLED_FIVE_MODEL_RESULTS_20261109.json`.
- Separate checkpoint and ONNX hashes are included in the downloadable archive. All 40 per-clip ASR observations and comparison transcripts are preserved. The uploaded data and publisher models are not replaced.

Source architecture: https://github.com/ceva-ip/DPDFNet .