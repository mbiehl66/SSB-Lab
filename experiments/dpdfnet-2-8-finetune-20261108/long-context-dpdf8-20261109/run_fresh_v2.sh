#!/usr/bin/env bash
# Fresh speaker-disjoint DPDFNet-8 model selection: stock, preserved step1 and optional new candidate.
set -euo pipefail
cd -- "$(dirname -- "$0")"
MANIFEST=eval/fresh_dev_clean_40/evaluation_manifest.json
ASR=model_whisper
[[ -s "$MANIFEST" ]] || { echo 'Generate frozen dev-clean cohort first' >&2; exit 2; }
[[ -s "$ASR/model.bin" ]] || { echo 'Offline ASR model missing' >&2; exit 2; }
python evaluate_wrr.py --manifest "$MANIFEST" --onnx models/stock8.onnx --asr "$ASR" --output runs/fresh_v2_stock
python evaluate_wrr.py --manifest "$MANIFEST" --onnx runs/long8_monitor_20261109/step0001.onnx --asr "$ASR" --output runs/fresh_v2_step1
python monitor_generalization.py --stock runs/fresh_v2_stock --candidate runs/fresh_v2_step1 --output reports/fresh_v2_step1_vs_stock.json
if [[ -n "${CANDIDATE_ONNX:-}" ]]; then
    [[ -s "$CANDIDATE_ONNX" ]] || { echo 'Candidate ONNX missing' >&2; exit 2; }
    python evaluate_wrr.py --manifest "$MANIFEST" --onnx "$CANDIDATE_ONNX" --asr "$ASR" --output runs/fresh_v2_candidate
    python monitor_generalization.py --stock runs/fresh_v2_stock --candidate runs/fresh_v2_candidate --output reports/fresh_v2_candidate_vs_stock.json
fi