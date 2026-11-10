# DPDFNet-8 — full-network two-second connected BPTT on the local CPU

**Date:** 2026-11-09 (America/Toronto). **Status:** one genuine full-network update completed, ONNX parity verified, and **all 40 held-out validation ASR conditions completed**; WRR did not exceed stock. This experiment starts from the recovered **stock** ONNX weights, not the earlier single-update checkpoint that failed to generalize.

## Change in training method

Previous attempts used standard PyTorch autograd over a 200-frame recurrent graph and exhausted the container's 4,294,967,296-byte memory limit. Freezing most of the encoder did not resolve the problem. In this experiment, the model runs 30 seconds of continuously carried state with no gradient for the first 28 seconds. It then stores 201 state vectors over the last 200 10-ms frames, each 57,060 floats. The entire backward recursion is recomputed in reverse one frame at a time, passing the derivative of the *next recurrent state* back into the current frame. The original loss weighting and AdamW optimizer are retained. The state is **not detached** inside the final 200-frame window.

This method is mathematically equivalent to standard BPTT for that final window, while limiting activation memory to approximately one frame plus saved state vectors. The earlier partial-parameter experiment failed; the successful experiment trains **3,558,554 of 3,559,067 parameters** (all except a pre-existing auxiliary SNR head without influence on enhanced audio).

## Numerical correctness

- Against ordinary untruncated autograd on a 17-frame toy recurrent model, accumulated loss and parameter gradients match (two tests).
- Against the actual recovered DPDFNet-8 network over eight frames, the loss matches exactly at displayed precision and **799 parameter-gradient tensors** match with maximum absolute difference **2.1828e-11**.
- The experimental trained model's ONNX output agrees with its PyTorch output over **180 frames**, max absolute difference **4.7684e-6**, relative RMS difference **9.55095e-7**.
- **41 unit, component and numerical tests passed**; original stock ONNX, continuity model 05, DPDFNet-2 and previous checkpoint archives remain untouched.

## Completed 30-second-context optimizer update

| Metric | Measured value |
|---|---:|
| Completed updates | 1 |
| Continuous passage | 30.00 s / 3,001 STFT frames |
| Gradient-bearing window | last 200 frames / 2.00 s, no detach within window |
| No-gradient recurrent warm-up | 2,801 frames |
| Training speaker | 6367 (training split) |
| Mixture SNR | −5.68498879 dB |
| Trainable parameters | 3,558,554 |
| Acoustic loss | 0.00179684787 |
| Unclipped gradient norm | 0.00450577354 |
| Recurrent-state gradient norm | 0.00117021031 |
| Elapsed CPU execution | 87.61 s |
| Peak process RSS | 517,828 KiB (~506 MiB) |
| Saved PyTorch checkpoint | `runs/adjoint_full_2s_stock_20261109/step0001.pt` |
| Exported ONNX | `runs/adjoint_full_2s_stock_20261109/step0001.onnx` |

**Primary selection metric:** speaker-disjoint WRR, weighted 5/35/35/20/5% across −10/−5/0/+5/+10 dB. Exactly one *stock*-defined worst clip per SNR is excluded consistently from both comparators; full results are retained. Suppression ceilings unchanged: 15/15/20/30/30 dB. WER and ASR insertions remain diagnostic, not vetoes.

## Reproducibility and interpretation

- Original recovered-stock `.pt` SHA-256: `9ee9d3963c12c2848ae4860fefd138998ff73ddf741c83590fc3dcc6ba2f78cd`.
- Training manifest SHA-256: `5f0399f9f3eab14ec243d99e8f3c6a383788b506265aa4d3f43d1f1d0ed4ffa7`.
- Trained checkpoint SHA-256: `31a620e56a06f2ba0a928b1fc241621f09a75bf5e96bc84ae461c1adac396e83`.
- Input speakers and source noise training/validation are disjoint. The frozen new-speaker cohort comprises eight `dev-clean` speakers with balanced noise-family assignments. It was previously used to evaluate the older long-context model, so treat it as a validation cohort rather than a fully untouched final test set.
- No QSB in primary training mixture. One optimizer update cannot establish convergence or generalization. The independent `test-clean` data is not used for checkpoint selection.

## WRR comparison

Complete eight-speaker / 40-clip evaluation on the previously frozen `dev-clean` cohort, using the same offline Faster-Whisper `base.en` beam=2, no VAD, the same model-specific SNR ceilings, and the same stock-defined five exclusions for all candidates. Each of the five SNR buckets has **366 reference words**. All processing is matched clip-by-clip; training never used these speakers.

| Model | Full weighted WRR | Stock-defined trimmed weighted WRR | Full weighted WER (diagnostic) |
|---|---:|---:|---:|
| Unchanged stock DPDFNet-8 | 43.1284% | **46.3517%** | 72.87% |
| Two-second connected-BPTT checkpoint | 42.1585% | 45.1982% | 91.16% |
| Candidate minus stock | −0.9699 pp | **−1.1535 pp** | +18.29 pp |

| SNR | Stock WRR (full) | New WRR (full) | Stock WRR (trimmed) | New WRR (trimmed) | Trimmed difference |
|---:|---:|---:|---:|---:|---:|
| −10 dB | 4.10% | 5.74% | 4.44% | 6.21% | +1.78 pp |
| −5 dB | 18.03% | 13.93% | 20.63% | 16.19% | **−4.44 pp** |
| 0 dB | 48.09% | 48.91% | 52.50% | 53.44% | +0.94 pp |
| +5 dB | 77.87% | 78.42% | 81.36% | 81.36% | 0.00 pp |
| +10 dB | 84.15% | 83.88% | 85.21% | 84.91% | −0.30 pp |

- Speaker-cluster bootstrap 95% interval for primary trimmed ΔWRR: **[−4.42, +2.32] percentage points**, calculated with 10,000 deterministic bootstrap draws. Eight speakers only; interval includes zero.
- Diagnostic trimmed weighted WER deterioration: **+9.70 pp**; insertions per 100 reference words **+8.55**. Neither measure is a primary selection veto.
- Source and exclusions frozen before this experiment. The previously used independent `test-clean` cohort is not touched; this `dev-clean` cohort is a repeated validation sample, **not** final untouched confirmation.
- **Checkpoint decision: `do_not_advance_on_wrr`.** Do not overwrite stock or deploy this model; retain as a validated computational experiment. The principal result is that longer, more efficient exact temporal credit assignment is technically feasible on the local CPU, not that one gradient update improves speech intelligibility.

Machine-readable comparisons are saved in `runs/adjoint_full_2s_stock_20261109/wrr_comparison.json`; every individual ASR hypothesis is in `runs/adjoint_full_2s_stock_20261109/wrr_fresh40/observations/*.json`.