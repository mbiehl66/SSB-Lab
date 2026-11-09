# DPDFNet-8: WRR-first, one-paired-outlier-per-SNR monitoring

**Date:** 2026-11-09. **Scope:** 40 speaker-disjoint WRR validation cases, 8 speakers × 5 SNR buckets. This is not the final independent test.

## Prespecified decision rule

- **Primary:** five-SNR weighted word recognition rate (WRR), weights **5% / 35% / 35% / 20% / 5%** for **−10 / −5 / 0 / +5 / +10 dB**.
- At each SNR, **exclude exactly one lowest-WRR case on the immutable stock DPDFNet-8 results**, breaking ties by speaker ID. Exclude that **same case** from all candidate checkpoints. A candidate cannot pick its own outlier; results remain paired.
- **Checkpoint advancement:** the candidate must have positive trimmed weighted WRR relative to stock, and trimmed WRR declines of no worse than 5 percentage points at either −5 or 0 dB. **Neither WER nor insertion count vetoes advancement**. Advancing means eligible for independent confirmation, not validated for deployment.
- **Transparency:** report full eight-case results as well as the seven-case trimmed results, per-SNR details, and speaker-level bootstrap uncertainty. Exclusions are fixed for all checkpoints and never chosen using candidate performance.
- **Caveat:** WRR = (N − substitutions − deletions) / N; insertion count does not enter directly, but the edit alignment still depends on the entire recognized text. Trimming one eighth of every bucket raises apparent performance and lowers the effective sample size; use the untrimmed scores and untouched test set as checks.

## Fixed exclusions

| SNR | Excluded speaker | Stock per-clip WRR | Reference words |
|---|---|---:|---:|
| -10 dB | 2159 | 0.00% | 60 |
| -5 dB | 60 | 5.97% | 67 |
| +0 dB | 8312 | 30.00% | 80 |
| +5 dB | 3374 | 44.64% | 56 |
| +10 dB | 3374 | 66.07% | 56 |

## Completed full-validation comparisons

| Model | Full weighted WRR | Trimmed weighted WRR | Δ trimmed vs stock | 95% speaker-bootstrap CI for Δ |
|---|---:|---:|---:|---:|
| Stock DPDFNet-8 | 46.60% | 49.72% | — | — |
| Original long-context step 1 | 47.71% | 50.33% | +0.61 pp | [-0.56, +1.78] pp |
| Conservative long-context step 1 | 46.34% | 49.40% | -0.32 pp | [-1.34, +0.62] pp |

### Trimmed WRR by SNR (7 cases per cell)

| SNR | Stock | Original step 1 | Conservative step 1 |
|---|---:|---:|---:|
| -10 dB | 4.50% | 7.16% | 5.52% |
| -5 dB | 24.90% | 25.93% | 23.86% |
| +0 dB | 58.85% | 59.28% | 58.85% |
| +5 dB | 78.70% | 79.11% | 78.90% |
| +10 dB | 88.84% | 86.61% | 87.83% |

## Interpretation

- Under the revised WRR-only gate, the original long-context step-1 model is **eligible for further independent confirmation**; the conservative step-1 model is **not advanced** because its trimmed weighted WRR is slightly below stock.
- The original model’s +0.61 percentage-point trimmed advantage is **small and uncertain**, with an eight-speaker bootstrap interval spanning zero. It is not a demonstrated generalization gain.
- No further optimizer updates occurred as part of this rescoring. These calculations reuse the complete, already generated matched ASR observations.
- Neither checkpoint is designated for production or used to modify the continuity-trained model 05.

## Reproduce

```bash
python monitor_generalization.py --stock runs/validation_stock8 --candidate runs/validation_step0001 --output runs/monitor_step0001_trimmed_WRR.json
python monitor_generalization.py --stock runs/validation_stock8 --candidate runs/validation_conservative_step0001 --output runs/monitor_conservative_step0001_trimmed_WRR.json
python -m pytest -q tests
```