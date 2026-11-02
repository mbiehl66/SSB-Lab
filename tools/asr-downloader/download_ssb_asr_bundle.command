#!/bin/bash
# Builds Linux x86-64 / Python 3.13 offline ASR bundle on a network-connected Mac or Linux computer.
# The result can be uploaded to the ChatGPT IF Audio Processing project.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PKG="$ROOT/SSB_ASR_Install_20261031"
MODEL="$PKG/asr_model"
WHL="$PKG/wheelhouse"
REV="fad79c08a643e3aa623adfae1c1861e50438482d"
URL="https://huggingface.co/Systran/faster-whisper-base.en/resolve/$REV"

if command -v python3.13 >/dev/null 2>&1; then
  PY=python3.13
elif command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  echo 'Python 3 with pip is required. See https://www.python.org/downloads/' >&2
  exit 1
fi

"$PY" -m pip --version >/dev/null || { echo 'Python pip is missing.' >&2; exit 1; }
command -v curl >/dev/null || { echo 'curl is required.' >&2; exit 1; }
command -v zip >/dev/null || { echo 'zip is required.' >&2; exit 1; }
mkdir -p "$MODEL" "$WHL"

echo 'Downloading the four exact Whisper model files (approximately 148 MB total)...'
for f in model.bin config.json tokenizer.json vocabulary.txt; do
    if [[ ! -s "$MODEL/$f" ]]; then
      curl --fail --show-error --location --retry 3 --connect-timeout 30 \
        "$URL/$f" --output "$MODEL/$f"
    fi
done

echo 'Verifying model SHA-256 checksums against the historical ASR manifest...'
"$PY" "$PKG/model_manifest.json" "$MODEL" <<'VERIFY'
import hashlib, json, sys
from pathlib import Path
manifest=json.loads(Path(sys.argv[1]).read_text())
root=Path(sys.argv[2])
for name,expected in manifest['sha256'].items():
    p=root/name
    actual=hashlib.file_digest(p.open('rb'), 'sha256').hexdigest()
    if actual != expected:
        raise SystemExit(f'FAILED SHA-256: {name}: {actual}; expected {expected}')
    print('OK', name, actual)
VERIFY

echo 'Downloading binary Linux x86-64 Python 3.13 wheels and all Python dependencies...'
"$PY" -m pip download \
   --only-binary=:all: \
   --platform manylinux_2_28_x86_64 \
   --platform manylinux_2_27_x86_64 \
   --platform manylinux_2_17_x86_64 \
   --platform manylinux2014_x86_64 \
   --python-version 3.13 \
   --implementation cp \
   --abi cp313 --abi abi3 --abi none \
   --requirement "$PKG/requirements-asr.txt" \
   --dest "$WHL"

echo 'Building the complete upload ZIP (can be several hundred MB)...'
OUT="$ROOT/SSB_ASR_Offline_Bundle_Linux_Py313.zip"
rm -f "$OUT"
(cd "$ROOT" && zip -q -r -9 "$OUT" SSB_ASR_Install_20261031 \
   -x '*/.venv/*' '*/__pycache__/*' '*/.DS_Store')
echo
printf 'SUCCESS. Upload this file to your project:\n%s\n' "$OUT"
