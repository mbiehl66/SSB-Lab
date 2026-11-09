#!/usr/bin/env bash
# Native CPU SSB DPDFNet-2/-8 training from parity-verified recovered 8k ONNX weights.
# Training is synchronous: the launcher does not detach or promise later delivery.
set -euo pipefail
cd -- "$(dirname -- "$0")"
SOURCE_ROOT="${SOURCE_ROOT:-${PWD}/inputs}"
STEPS="${STEPS:-1000}"
BLOCKS="${BLOCKS:-2,8}"
WHISPER_DIR="${WHISPER_DIR:-base.en}"
if [[ -f wisper.zip && ! -f whisper_model/model.bin && "$WHISPER_DIR" == base.en ]];then
  mkdir -p whisper_model
  unzip -q -o -j wisper.zip model.bin config.json tokenizer.json vocabulary.txt -d whisper_model
  WHISPER_DIR="${PWD}/whisper_model"
fi
[[ -d "$SOURCE_ROOT" ]] || { echo "Missing SOURCE_ROOT directory: $SOURCE_ROOT" >&2; exit 2; }
for file in SSB_train_opus_part_01.zip SSB_train_opus_part_02.zip 'Solar noise 1a.mp4' 'Solar noise 2a.mp4' 'Furnace Noise 1.mp4' 'Furnace noise 2a.mp4'; do
    [[ -s "$SOURCE_ROOT/$file" ]] || { echo "Missing: $SOURCE_ROOT/$file" >&2;exit 2; }
done
command -v ffmpeg >/dev/null || { echo 'Install ffmpeg first.' >&2;exit 2; }
# Use Python >= 3.11 and dependencies described in README; install automatically.
if [[ ! -d .venv ]]; then python3 -m venv .venv;fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install torch 'numpy<3' scipy soundfile einops onnxruntime faster-whisper pytest librosa
if [[ ! -f data/manifest.json || "${REBUILD_DATA:-0}" == 1 ]];then
   python prepare.py --source-root "$SOURCE_ROOT" --output data
fi
python - <<'PY'
import json,hashlib
from pathlib import Path
p=Path('data/manifest.json');j=json.loads(p.read_text())
assert len(j['speech'])==1664, 'Incomplete corpus (expected 1664 utterances)'
assert len(j['train_speakers'])==32 and len(j['val_speakers'])==8
assert not (set(j['train_speakers']) & set(j['val_speakers']))
sha=hashlib.sha256(p.read_bytes()).hexdigest()
expected=json.loads(Path('PROVENANCE.json').read_text())['dataset_sha256']
if sha!=expected:
 raise SystemExit(f'Corpus manifest provenance mismatch: {sha} vs {expected}. Cannot resume pre-existing optimizer safely.')
print('Verified corpus',len(j['speech']),'manifest SHA256',sha)
PY
if [[ ! -f validation/evaluation_manifest.json ]];then
  if [[ -f SSB_DPDFNet_WRR_Validation40_5SNR.zip ]];then
    mkdir -p validation
    unzip -q -o -j SSB_DPDFNet_WRR_Validation40_5SNR.zip 'wrr_validation/*' -d validation
  fi
fi
if [[ ! -f validation/evaluation_manifest.json ]];then
 echo '40-clip validation set missing; place SSB_DPDFNet_WRR_Validation40_5SNR.zip next to this script.' >&2;exit 2
fi
mkdir -p results
IFS=',' read -r -a block_array <<< "$BLOCKS"
for blocks in "${block_array[@]}";do
 case "$blocks" in 2) frames=32;; 8) frames=24;; *)echo "Blocks must be 2,8" >&2;exit 2;;esac
 model="dpdfnet${blocks}_8khz"
 initial="recovered/${model}_recovered.pt"
 stock="stock/${model}.onnx"
 out="runs/dpdf${blocks}"
 mkdir -p "$out"
 # User can choose e.g. STEPS=100 to get a measured interim result.
 for milestone in 100 250 500 750 1000;do
  if ((milestone > STEPS));then milestone="$STEPS";fi
  if ((milestone <= 0));then break;fi
  done_count=0
  if [[ -f "$out/last.pt" ]];then
   done_count="$(python -c 'import sys,torch;print(torch.load(sys.argv[1],map_location="cpu",weights_only=False)["step"])' "$out/last.pt")"
  fi
  if ((done_count < milestone));then
    resume=()
    [[ -s "$out/last.pt" ]] && resume=(--resume "$out/last.pt")
    python train_stream.py --blocks "$blocks" --initial "$initial" --manifest data/manifest.json \
       --output "$out" --steps "$milestone" --frames "$frames" --threads "${THREADS:-1}" \
       --lr "${LR:-0.00003}" --seed 20261109 "${resume[@]}" | tee -a "$out/train.log"
  fi
  saved_checkpoint="$out/step${milestone}.pt"
  if [[ ! -s "$saved_checkpoint" ]];then
    current_step="$(python -c 'import sys,torch;print(torch.load(sys.argv[1],map_location="cpu",weights_only=False)["step"])' "$out/last.pt")"
    if ((current_step != milestone));then
      echo "Missing immutable checkpoint for step $milestone; current step=$current_step" >&2
      exit 4
    fi
    cp "$out/last.pt" "$saved_checkpoint"
  fi
  model_onnx="$out/step${milestone}.onnx"
  if [[ ! -s "$model_onnx" ]];then
    python patch_onnx.py --stock "$stock" --checkpoint "$saved_checkpoint" --output "$model_onnx"
  fi
  python check_parity.py --blocks "$blocks" --checkpoint "$saved_checkpoint" --onnx "$model_onnx" \
     --wav validation/val_speaker_1098_snr_-5.wav --frames 180
  report_dir="results/${model}/step${milestone}"
  if [[ ! -f "$report_dir/aggregate.json" ]] || [[ "$(python -c 'import json,sys;print(json.load(open(sys.argv[1])).get("capped",{}).get("complete",False))' "$report_dir/aggregate.json" 2>/dev/null || echo False)" != "True" ]];then
   python score_stream.py --onnx "$model_onnx" --manifest validation/evaluation_manifest.json \
     --whisper "$WHISPER_DIR" --out "$report_dir" --threads "${ASR_THREADS:-2}"
  fi
  if [[ ! -f "$out/wrr_milestones.json" ]] || ! python -c 'import sys,json;assert any(x["step"]==int(sys.argv[2]) for x in json.load(open(sys.argv[1])))' "$out/wrr_milestones.json" "$milestone" >/dev/null 2>&1;then
   python select_wrr.py --blocks "$blocks" --step "$milestone" --report "$report_dir/aggregate.json" \
     --onnx "$model_onnx" --checkpoint "$saved_checkpoint" --registry "$out/wrr_milestones.json"
  fi
  if ((milestone == STEPS));then break;fi
 done
done