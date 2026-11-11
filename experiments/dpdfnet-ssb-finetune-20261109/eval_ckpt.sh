#!/bin/bash
# Usage: eval_ckpt.sh <step> [seeds]
# Runs five per-SNR shards in parallel (distinct output names, no collisions),
# then scores weighted WRR against the frozen baseline.
set -u
STEP=${1:?step}
SEEDS=${2:-3}
PY=~/.venvs/ssb-train/bin/python
ROOT=/Users/mbiehl/SSB-Lab
CLIPS="test_121_121726_0000 test_1221_135767_0001 test_1284_134647_0000 test_1995_1837_0000 test_2830_3980_0000 test_3570_5695_0001 test_4077_13751_0000"
OUT=ckpt${STEP}
pids=()
for SNR in -10 -5 0 5 10; do
  $PY "$ROOT/experiments/ssb-speaker-disjoint/run_single_engine.py" \
    --engine "dpdfnet8_16k:step=${STEP}" --mode develop --beam 2 --seeds "$SEEDS" \
    --snrs "$SNR" --clips $CLIPS --out-name "${OUT}_s${SNR}" \
    > "$ROOT/experiments/dpdfnet-ssb-finetune-20261109/logs/eval_${STEP}_s${SNR}.log" 2>&1 &
  pids+=($!)
done
for p in "${pids[@]}"; do wait "$p"; done
$PY "$ROOT/experiments/dpdfnet-ssb-finetune-20261109/score_wrr.py" \
  "$ROOT/work/gaussian_eval/ssb_disjoint_results/${OUT}_s-10" \
  "$ROOT/work/gaussian_eval/ssb_disjoint_results/${OUT}_s-5" \
  "$ROOT/work/gaussian_eval/ssb_disjoint_results/${OUT}_s0" \
  "$ROOT/work/gaussian_eval/ssb_disjoint_results/${OUT}_s5" \
  "$ROOT/work/gaussian_eval/ssb_disjoint_results/${OUT}_s10" \
  --seeds "$SEEDS" --per-snr
