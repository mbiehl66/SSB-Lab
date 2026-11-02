#!/bin/bash
# Install Faster Whisper and download model weights INSIDE this project folder.
set -euo pipefail
cd "$(dirname "$0")"
PYTHON=${PYTHON:-python3}
MODEL=${ASR_MODEL:-base.en}
"$PYTHON" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-asr.txt
mkdir -p models
.venv/bin/python - "$MODEL" "$(pwd)/models" <<'PY'
from faster_whisper import WhisperModel
from sys import argv
print('Downloading project-local model',argv[1], 'to', argv[2],flush=True)
WhisperModel(argv[1], device='cpu', compute_type='int8', download_root=argv[2], local_files_only=False)
print('SUCCESS: ASR weights loaded on CPU; model stored under project/models/')
PY
.venv/bin/python verify_asr.py --model "$MODEL" --model-dir "$(pwd)/models"
echo "ASR installed. To run: .venv/bin/python asr_pipeline.py /path/to/manifest.csv --out results/experiment1"
