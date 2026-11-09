# Long-context DPDFNet-8 continuation attempt — November 9, 2026

The WRR-first and paired one-worst-clip-per-SNR monitoring changes were applied and verified first. Full eight-speaker comparisons were recomputed without new ASR inference; results are in `WRR_TRIMMED_MONITOR_20261109.md`.

A continuation from `runs/long8_monitor_20261109/last.pt` was attempted to reach training step 2 using `--steps 2 --clip-seconds 30 --tbptt-seconds 1 --grad-tail-seconds 2 --lr 3e-6 --threads 1 --seed 20261109 --resume ...`. The execution exceeded a 200-second container timeout and was terminated before producing an additional optimizer checkpoint. Verification of `last.pt`, `history.jsonl`, and `snapshots/` confirmed **step=1 only**, one history row, and `step0001.pt` only. **No step-2 optimizer update may be claimed.**

The only completed checkpoint remains the previously evaluated 30-second-context step 1. Its one-outlier-per-SNR trimmed WRR gain against stock was **+0.615 percentage points**, with an exploratory speaker-bootstrap interval **[−0.561, +1.780] pp** (including zero). The conservative step-1 gain was **−0.322 pp**. No production checkpoint has been selected; independent final test remains untouched.

The monitor reports WER and insertions without using them as independent vetoes. All **25 local tests passed** after the monitoring change. The original checkpoint and full untrimmed observations were retained.