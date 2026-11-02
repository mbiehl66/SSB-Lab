#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mode="${1:-online}"
python_cmd="${PYTHON:-python3}"
if ! "$python_cmd" -c 'import sys; assert sys.version_info >= (3,11), "Python >=3.11 required for the pinned dependency versions"'; then
    echo 'Install Python 3.11 or newer and retry.' >&2; exit 1
fi
"$python_cmd" -m venv .venv
. .venv/bin/activate
if [[ "$mode" == "--offline" ]]; then
    if [[ ! -d wheelhouse ]]; then echo 'Missing wheelhouse. Run prepare_offline_bundle.sh on an internet-connected machine first.' >&2; exit 1; fi
    python -m pip install --no-index --find-links=wheelhouse -r requirements-asr.txt
    python fetch_model.py --dir asr_model --verify-only
elif [[ "$mode" == "online" || "$mode" == "--online" ]]; then
    python -m pip install -r requirements-asr.txt
    python fetch_model.py --dir asr_model
else
    echo 'Usage: ./install_asr.sh [--online|--offline]' >&2; exit 2
fi
python verify_asr.py
printf '\nREADY. Example: .venv/bin/python transcribe_batch.py /path/to/wavs --output transcripts.csv\n'
