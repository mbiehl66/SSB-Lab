#!/usr/bin/env bash
set -euo pipefail

# Offline setup for the SSB audio tools using the supplied CPython 3.12 wheel bundle.
# Usage: ./setup_ssb_audio_env.sh [wheelhouse.zip] [venv-directory]
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WHEEL_ZIP="${1:-$SCRIPT_DIR/SSB_Py312_Linux_Wheels_fixed.zip}"
VENV_DIR="${2:-$SCRIPT_DIR/ssb-audio-venv}"
EXTRACT_DIR="$SCRIPT_DIR/.ssb-wheelhouse"

if [[ ! -f "$WHEEL_ZIP" ]]; then
  echo "Wheel bundle not found: $WHEEL_ZIP" >&2
  echo "Place SSB_Py312_Linux_Wheels_fixed.zip next to this script or pass its path." >&2
  exit 2
fi
if ! command -v python3.12 >/dev/null 2>&1; then
  echo "Python 3.12 is required (python3.12 was not found)." >&2
  exit 2
fi

mkdir -p "$EXTRACT_DIR"
python3.12 - "$WHEEL_ZIP" "$EXTRACT_DIR" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as zf:
    zf.extractall(sys.argv[2])
PY

WHEEL_DIR="$(find "$EXTRACT_DIR" -type d -name '*Wheels*' -print -quit)"
if [[ -z "$WHEEL_DIR" ]]; then
  WHEEL_DIR="$EXTRACT_DIR"
fi

python3.12 -m venv "$VENV_DIR"
"$VENV_DIR/bin/python" -m pip install --no-index --find-links "$WHEEL_DIR" \
  'dpdfnet==0.6.0' 'faster-whisper==1.2.1'
"$VENV_DIR/bin/python" -m pip check
"$VENV_DIR/bin/python" - <<'PY'
import dpdfnet, onnxruntime, faster_whisper
print('Environment ready: DPDFNet, ONNX Runtime, and Faster Whisper import successfully.')
print('ONNX Runtime:', onnxruntime.__version__)
print('Faster Whisper:', faster_whisper.__version__)
PY

echo "Activate with: source \"$VENV_DIR/bin/activate\""