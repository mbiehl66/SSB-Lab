#!/usr/bin/env bash
# End-to-end matched DPDFNet-2/8 fine-tuning launcher, for a laptop with Internet.
# Required: source ZIPs + MP4 noises (+ optional test-clean.tar.gz) in SOURCE_ROOT.
set -euo pipefail
cd -- "$(dirname -- "$0")"
SOURCE_ROOT="${SOURCE_ROOT:-.}"
EPOCHS="${EPOCHS:-10}"
BATCH="${BATCH:-2}"
CHUNK_SECONDS="${CHUNK_SECONDS:-2.0}"
THREADS="${THREADS:-4}"
DEVICE="${DEVICE:-cpu}"
TRAIN_PASSAGES="${TRAIN_PASSAGES:-800}"
VAL_PASSAGES="${VAL_PASSAGES:-96}"
export TOKENIZERS_PARALLELISM=false

for file in SSB_train_opus_part_01.zip SSB_train_opus_part_02.zip 'Solar noise 1a.mp4' 'Solar noise 2a.mp4' 'Furnace Noise 1.mp4' 'Furnace noise 2a.mp4'; do
  if [[ ! -f "$SOURCE_ROOT/$file" ]]; then
    echo "Missing required dataset file: $SOURCE_ROOT/$file" >&2; exit 2
  fi
done
command -v ffmpeg >/dev/null || { echo 'Install ffmpeg first.' >&2; exit 2; }
command -v git >/dev/null || { echo 'Install git first.' >&2; exit 2; }

if [[ ! -d .venv ]]; then python3 -m venv .venv; fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install 'torch>=2.6' 'numpy<3' scipy soundfile librosa einops pytest huggingface_hub onnx onnxruntime 'faster-whisper==1.2.1'
if [[ ! -d vendor/DPDFNet/.git ]]; then
  mkdir -p vendor
  git clone https://github.com/ceva-ip/DPDFNet.git vendor/DPDFNet
fi
GIT_REV="$(git -C vendor/DPDFNet rev-parse HEAD)"
printf '%s\n' "$GIT_REV" > official_upstream_revision.txt
mkdir -p vendor/DPDFNet/model_zoo/checkpoints vendor/DPDFNet/model_zoo/onnx
hf download Ceva-IP/DPDFNet --include 'checkpoints/dpdfnet2_8khz.pth' 'checkpoints/dpdfnet8_8khz.pth' --local-dir vendor/DPDFNet/model_zoo
# Check that the exact advertised weights exist before spending training compute.
for blocks in 2 8; do
  test -s "vendor/DPDFNet/model_zoo/checkpoints/dpdfnet${blocks}_8khz.pth" || { echo "Missing .pth for $blocks blocks" >&2; exit 2; }
done
python -m pytest -q tests
if [[ ! -f data/manifest.json ]] || [[ "${REBUILD_DATA:-0}" == 1 ]]; then
  python prepare.py --source-root "$SOURCE_ROOT" --output data
fi
python make_validation_wrr.py --data-manifest data/manifest.json --transcripts "$SOURCE_ROOT/SSB_transcripts.zip" --output wrr_validation
python - <<'PY'
import json
from pathlib import Path
j=json.loads(Path('data/manifest.json').read_text())
if len(j['speech']) < 300: raise SystemExit('Refusing truncated smoke-test manifest; set REBUILD_DATA=1')
if set(j['train_speakers']) & set(j['val_speakers']): raise SystemExit('Training speaker leakage')
print('Training data: ', len(j['speech']),'utterances, ',len(j['train_speakers']),'train speakers, ',len(j['val_speakers']),'validation speakers')
PY
for blocks in 2 8; do
  model="dpdfnet${blocks}_8khz"
  weight="vendor/DPDFNet/model_zoo/checkpoints/$model.pth"
  result="results/$model"
  mkdir -p "$result"
  cp official_upstream_revision.txt "$result/official_upstream_revision.txt"
  args=(--blocks "$blocks" --official-repo vendor/DPDFNet --pretrained "$weight" --manifest data/manifest.json --epochs "$EPOCHS" --batch "$BATCH" --chunk-seconds "$CHUNK_SECONDS" --train-passages "$TRAIN_PASSAGES" --val-passages "$VAL_PASSAGES" --threads "$THREADS" --device "$DEVICE" --wrr-manifest wrr_validation/evaluation_manifest.json --asr-model "${ASR_MODEL:-base.en}")
  if [[ -f "$result/last.pt" ]]; then args+=(--resume "$result/last.pt"); fi
  python train.py "${args[@]}" | tee -a "$result/train_stdout.log"
  # best_wrr.pt is WRR-selected, not merely lowest acoustic loss.
  test -s "$result/best_wrr.pt" || { echo 'Missing WRR-selected checkpoint' >&2; exit 2; }
  python export_checkpoints.py --checkpoint "$result/best_wrr.pt" --blocks "$blocks" --output "$result/weights_only.pth"
  PYTHONPATH=vendor/DPDFNet python -m onnx_model.export_dpdfnet_8khz_to_onnx \
    --checkpoint "$PWD/$result/weights_only.pth" --output "$PWD/$result/$model.onnx" \
    --dprnn-num-blocks "$blocks"
done
if [[ -f "$SOURCE_ROOT/test-clean.tar.gz" ]]; then
  python make_evaluation.py --test-tar "$SOURCE_ROOT/test-clean.tar.gz" --output evaluation
fi
if [[ -f evaluation/evaluation_manifest.json ]]; then
  for blocks in 2 8; do
    model="dpdfnet${blocks}_8khz"
    python predict_onnx.py --official-repo vendor/DPDFNet \
      --onnx "results/$model/$model.onnx" --manifest evaluation/evaluation_manifest.json \
      --output "evaluation/enhanced_dpdf${blocks}"
  done
  # Generate stock matched predictions too for an uncontaminated improvement test.
  hf download Ceva-IP/DPDFNet --include 'onnx/dpdfnet2_8khz.onnx' 'onnx/dpdfnet8_8khz.onnx' --local-dir vendor/DPDFNet/model_zoo
  for blocks in 2 8; do
    python predict_onnx.py --official-repo vendor/DPDFNet \
      --onnx "vendor/DPDFNet/model_zoo/onnx/dpdfnet${blocks}_8khz.onnx" \
      --manifest evaluation/evaluation_manifest.json --output "evaluation/stock_dpdf${blocks}"
  done
  ASR="${ASR_MODEL:-base.en}"
  for label in raw enhanced_dpdf2 enhanced_dpdf8 stock_dpdf2 stock_dpdf8; do
    if [[ "$label" == raw ]]; then directory=evaluation; else directory="evaluation/$label"; fi
    python score_asr.py --manifest evaluation/evaluation_manifest.json \
      --audio-dir "$directory" --output "results/asr_$label" --model-path "$ASR"
  done
  python compare_asr.py --root results --output results/comparison
else
  echo 'No test-clean.tar.gz or prepared evaluation/evaluation_manifest.json: checkpoints exported; held-out ASR skipped.'
fi
printf '\nModel checkpoints and reports in ./results\n'