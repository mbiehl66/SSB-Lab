# DPDFNet-8 step 2: execution, parity and WRR audit

**Status:** optimizer update 2 completed; **not selected**. Earlier step 1 is retained.

## Training

- Source: recovered stock DPDFNet-8 weights; resumed exactly from step-1 optimizer checkpoint.
- Passage: **30 seconds** of continuous recurrent-state context; one reset at passage start.
- Backpropagation: last **2 seconds**, split into 1-second truncated chunks, **one optimizer update**.
- Source speaker for update: **78**; mixed SNR: **−1.6044 dB**.
- Loss: **0.000971075**; gradient norm: **0.002026169**.
- Saved total optimizer updates: **2**.
- ONNX-vs-PyTorch 180-frame parity: relative RMSE **4.61263e−7**, maximum absolute error **2.20537e−6**.

## Complete eight-speaker validation (40 paired recordings)

Five SNR buckets −10/−5/0/+5/+10 dB with WRR weights **5/35/35/20/5%**.
Exactly one lowest-WRR **stock** recording is excluded at each SNR, identically across all checkpoints; full scores also retained.

| Model | Full WRR % | Trimmed WRR % | Full WER % |
|---|---:|---:|---:|
| Stock DPDFNet-8 | 46.603 | 49.718 | 62.268 |
| Step 1 | 47.714 | 50.333 | 65.610 |
| Step 2 | 45.765 | 48.532 | 65.965 |

- Step 2 vs step 1 trimmed WRR difference: **−1.801 percentage points**.
- Step 2 vs stock trimmed WRR difference: **−1.186 percentage points**.
- Step-2 bootstrap 95% interval versus stock (trimmed): **[−2.687, +0.173] pp**; eight speakers, descriptive only.
- Gate: **do_not_advance_on_wrr**. WER and insertion counts are diagnostics, not independent vetoes.

## WRR by SNR (untrimmed)

| SNR | Stock | Step 1 | Step 2 |
|---|---:|---:|---:|
| −10 dB | 4.01% | 6.38% | 3.46% |
| −5 dB | 22.59% | 23.13% | 20.40% |
| 0 dB | 54.64% | 56.65% | 55.37% |
| +5 dB | 75.23% | 76.14% | 73.95% |
| +10 dB | 86.52% | 84.88% | 85.61% |

## Interpretation

Step 2 did not generalize better on the current validation set. Training loss alone is not a checkpoint-selection criterion. The two-second gradient horizon is **not** equivalent to 30-second backpropagation. Only eight validation speakers were evaluated, and the reserved independent test set has not been used for checkpoint selection.

## Controls and artifacts

- **25 unit and monitoring tests passed** after evaluation.
- The original step-1 PyTorch checkpoint is preserved separately; stock ONNX, continuity model 05, and production code remain unmodified.
- A downloadable step-2 archive contains the PyTorch checkpoint, parity-validated ONNX, all 40 per-clip ASR observations, paired-trim bootstrap report, and training history.
