#!/usr/bin/env bash
# Requires internet connectivity, and should be run on the SAME OS/CPU architecture/Python version as the offline target.
set -euo pipefail
cd "$(dirname "$0")"
python_cmd="${PYTHON:-python3}"
"$python_cmd" -m venv .venv
. .venv/bin/activate
python -m pip download -r requirements-asr.txt --dest wheelhouse
python -m pip install --no-index --find-links=wheelhouse -r requirements-asr.txt
python fetch_model.py --dir asr_model
python verify_asr.py
printf '\nOffline-ready: copy this entire directory, including wheelhouse/ and asr_model/, to your target machine.\n'
