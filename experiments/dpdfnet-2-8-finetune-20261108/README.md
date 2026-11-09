# SSB Speech Lab: DPDFNet-2 versus DPDFNet-8 fine-tuning

**Status: the complete 1,664-utterance corpus and 32 new held-out test clips were prepared and audited; 37 component tests pass. Pretrained checkpoints have not been fine-tuned in this environment.** Do not label the resulting untrained package or the current stock ONNX weights as a newly trained model.

This project fine-tunes **CEVA's actual 8-kHz PyTorch DPDFNet-2 and DPDFNet-8 architectures** (2 and 8 DPRNN blocks). It does **not** create an unrelated spectrogram model and call it DPDFNet. Both runs use the same speaker/noise splits and the same data-generation seeds. Starting checkpoints must be downloaded from the publisher: https://huggingface.co/Ceva-IP/DPDFNet/tree/main/checkpoints. Official PyTorch architecture: https://github.com/ceva-ip/DPDFNet .

## Automated execution on a Mac/Linux laptop

Place the two `SSB_train_opus_part_*.zip` archives and four solar/furnace MP4 recordings in a single folder, e.g. `/path/to/SSB_inputs`. Optionally place `test-clean.tar.gz` in the same folder for evaluation, or extract the supplied separate 32-clip evaluation archive into `evaluation/` next to the scripts. Then run from the kit folder:

```bash
SOURCE_ROOT="/path/to/SSB_inputs" bash run_laptop.sh
```

This executes both trainings, validates and exports both best checkpoints to ONNX, and (when `test-clean.tar.gz` or the prepared 32-clip evaluation archive is present) uses the 32 held-out clips, raw/stock/fine-tuned matched enhanced audio, S/D/I + WER/WRR reports, paired descriptive speaker bootstraps, and measured ONNX inference RTF. Running twice resumes from `last.pt` where compatible. This script requires Internet on the laptop and enough local disk/RAM/CPU. Full-laptop execution was not possible in the present ChatGPT runtime. Do not compare checkpoints until official exporter parity validation succeeds.

Optional control environment variables: `EPOCHS` (default 10), `CHUNK_SECONDS` (default 2.0 s), `BATCH` (default 2), `THREADS` (default 4), `DEVICE` (default cpu, or cuda/mps), `ASR_MODEL` (default base.en), `REBUILD_DATA=1` to regenerate source audio. For memory-constrained machines reduce `BATCH` to 1. The official streaming ONNX exporter is configured for validation (no `--skip-validation`).

The full data-preparation audit is in [`AUDIT_20261108.md`](AUDIT_20261108.md). See also `compare_asr.py`, `predict_onnx.py`, and `export_checkpoints.py`.

## Quick start (Mac/Linux laptop)

```bash
# Python 3.11+ and ffmpeg must be installed; on macOS, brew install ffmpeg
python3 -m venv .venv
source .venv/bin/activate
pip install torch numpy scipy pytest soundfile einops huggingface_hub onnx onnxruntime
# Clone upstream to preserve the correct architecture and exporter.
git clone https://github.com/ceva-ip/DPDFNet.git vendor/DPDFNet
# Preferred: pin the exact upstream Git SHA in an archival copy for reproducibility.
# Download real PyTorch checkpoints, NOT just the ONNX inference models.
hf download Ceva-IP/DPDFNet --include 'checkpoints/dpdfnet2_8khz.pth' 'checkpoints/dpdfnet8_8khz.pth' --local-dir vendor/DPDFNet/model_zoo
# Place the 2 Opus ZIPs and the 4 environmental MP4 noise recordings in INPUT_ROOT.
python prepare.py --source-root INPUT_ROOT --output data
pytest -q tests
# Optional very short CPU smoke test before both full runs:
python train.py --blocks 2 --official-repo vendor/DPDFNet --pretrained vendor/DPDFNet/model_zoo/checkpoints/dpdfnet2_8khz.pth --epochs 1 --train-passages 2 --val-passages 2 --chunk-seconds 1
# Real fine-tuning: both models, matched seeds/data, separate checkpoints.
python train.py --blocks 2 --official-repo vendor/DPDFNet --pretrained vendor/DPDFNet/model_zoo/checkpoints/dpdfnet2_8khz.pth --epochs 10
python train.py --blocks 8 --official-repo vendor/DPDFNet --pretrained vendor/DPDFNet/model_zoo/checkpoints/dpdfnet8_8khz.pth --epochs 10
```

For CUDA specify `--device cuda`; `--device mps` on Apple Silicon is *experimental* (native complex STFT and model operations may lack MPS support). CPU is the compatible fallback. `--resume results/dpdfnet2_8khz/last.pt` restarts a matching interrupted run. **Pre-trained model loading uses strict shape/key validation**: do not silently fine-tune randomly initialized weights if the checkpoint is missing or incompatible.

## Held-out ASR test preparation

```bash
# Generate 32 genuinely new, matched acoustic test files: 8 held-out speakers × 4 SNRs.
python make_evaluation.py --test-tar INPUT_ROOT/test-clean.tar.gz --output evaluation
# After applying the *same* enhancement chain to each file, preserving every WAV stem:
#   evaluation/                     = raw baseline (the input as saved)
#   evaluation/enhanced_dpdf2/      = model-2 result WAVs (identical basenames)
#   evaluation/enhanced_dpdf8/      = model-8 result WAVs (identical basenames)
# The enhancement step requires the official DPDFNet ONNX inference after checking numerical parity; apply the frozen research caps (suppression_policy.py) to both model-2 and model-8 outputs.
python score_asr.py --manifest evaluation/evaluation_manifest.json --audio-dir evaluation --output results/asr_raw --model-path path/to/faster-whisper-base.en
python score_asr.py --manifest evaluation/evaluation_manifest.json --audio-dir evaluation/enhanced_dpdf2 --output results/asr_dpdf2 --model-path path/to/faster-whisper-base.en
python score_asr.py --manifest evaluation/evaluation_manifest.json --audio-dir evaluation/enhanced_dpdf8 --output results/asr_dpdf8 --model-path path/to/faster-whisper-base.en
```

The scorer refuses to silently skip missing prediction WAVs. It reports substitutions, deletions and insertions and both WER and WRR per SNR. **An independent confirmation set is never used for hyperparameter selection**; first verify generated clean clips, checkpoint loading and converted ONNX parity on development data.

## Protocol and limitations

* Dataset: 32 train and 8 validation speakers from the supplied two Opus archives (using the exact 20261107 seed-based split from RNNoise), dev/test-clean completely withheld. The transcript archive is not needed for enhancement fine-tuning but required for external ASR assessment.
* The four supplied ambient recordings: solar 1a / furnace 1 for training, solar 2a / furnace 2a for validation. Gaussian and colored bandlimited noise augmentation is produced with deterministic random seeds. **The validation noise recordings are much too short for a conclusive generalization claim.** More genuinely independent receive noise is strongly desirable.
* 8 kHz, bandpass 280–3100 Hz. SNR mixture range −15 through +6 dB; no synthesized QSB in the primary run (the project changed the RNNoise primary protocol on 8 Nov 2026). Noise is *not* subtracted from the clean target. No dry-signal mixing.
* For each nominal 20.03 s generated passage, the default laptop training window is a **random 2.0 s crop**, because full backpropagation through 20 s of DPDFNet-8 is much more memory intensive than RNNoise. Use `--chunk-seconds 20.03` to request full-passage backpropagation on a machine with enough memory. This is a justified computational deviation from the RNNoise regimen and must not be described as identical BPTT.
* Same training steps, initial seed, learning rate (AdamW 0.0003), loss weighting, 800 train and 96 validation examples per epoch. Validation mixtures remain fixed across epochs. The model checkpoint is selected on *WRR from separate training-validation speakers* (with WER recorded); independent test-set WER/WRR is not used for selection. The minimum acoustic-validation-loss checkpoint is also retained for auditing.
* Loss: waveform L1 with an explicit speech-onset preservation weight and 600–3100 Hz spectrogram emphasis. **This is a new DPDFNet fine-tuning objective**, not a claim to reproduce the original model's undisclosed training loss. Test for improvement over the stock checkpoint before deployment.
* **Still required after training:** strict paired 8+ unseen test-clean speakers × −10, −5, 0, +5 dB, raw/stock DPDF-2/stock DPDF-8/fine-tuned-2/fine-tuned-8/reference model 05, Whisper base.en beam 2 VAD disabled, WRR and WER (including S/D/I) independently by SNR, plus 1-minute real-radio listening tests and CPU real-time-factor measurements. Do not designate a winner from training loss alone. Existing optimized continuity-trained DPDF-2 model 05 is not overwritten.
* Official upstream **PyTorch** model and its **ONNX streaming** exporter are different modules. Before importing an exported fine-tuned ONNX model into the live application, run the official converter (`onnx_model/export_dpdfnet_8khz_to_onnx.py`) and perform runtime numerical parity and streaming state-reset tests. The trainer saves `{'state_dict': ...}` so that the converter may require extraction of its `state_dict` to a plain `.pth` file.

## Current environment

This ChatGPT runtime exposes CPU-only PyTorch but not the official trainable DPDFNet code or two publisher `.pth` checkpoints locally; it has only the supplied **stock DPDFNet-2 8-kHz ONNX**. All 1,664 utterances and 32 held-out clips were prepared; 37 automated tests pass. Consequently, **neither full network has been fine-tuned here**. Full training must be executed on a machine with the official dependencies and checkpoints.

## WRR-first selection and frozen suppression ceiling (9 November revision)

**Primary model-training evaluation objective:** maximise **word recognition rate** (WRR) on **eight training-validation speakers**, using *reference-word hits* `(N−S−D)/N`, where `N` is the number of reference words and `S`,`D` are ASR substitutions and deletions. WRR is **not** `1−WER` when there are insertions. All evaluated outputs also record `(S,D,I)`, WER `(S+D+I)/N`, and each SNR independently. The neural network still backpropagates the onset-/high-frequency-weighted **differentiable acoustic loss** because WRR requires nondifferentiable speech decoding. The best checkpoint is now selected by **validation WRR**, with WER as a tie-breaker; minimum acoustic-validation-loss checkpoint is stored as `best_loss.pt` for separate analysis.

The held-out 32 test-clean clips **must not** influence checkpoint selection, epoch selection, ceiling choice, architecture tuning or loss weight. To construct the separate WRR-validation corpus, `run_laptop.sh` requires the originally supplied `SSB_transcripts.zip`; `make_validation_wrr.py` joins transcripts to *validation-only* decoded audio (8 speakers, 2 utterances per speaker, 4 SNRs, 32 examples), with four seconds of noise-only pre-roll. Validation uses fresh deterministic mixed audio and disjoint real-noise files; it is not a second independent test. The primary selection score is a **prespecified researcher-priority weighted mean across SNRs** (`−10:0.30, −5:0.30, 0:0.25, +5:0.15`). These weights are a declared modeling decision, not an empirically determined optimal weighting. All per-SNR WRR, WER, S/D/I and full hypotheses are saved in each architecture's `validation_wrr.jsonl` after **every** epoch; the WRR-selected checkpoint is `best_wrr.pt` and drives ONNX export. An optional acoustic-loss-only execution without `--wrr-manifest` remains possible, but is not the canonical runner.

**Frozen post-DPDF suppression policy** from the previous SSB-Lab [`DPDF ceiling tradeoff`](../dpdf-ceiling-tradeoff-20261106/FINAL_REPORT.md):

| Known nominal mixed SNR | Maximum post-DPDF attenuation cap | Evidence and caution |
|---:|---:|---|
| −10 dB or weaker | 15 dB | *Conservative extrapolation*: prior holdout did not establish a ceiling at −10 dB. |
| −5 dB | 15 dB | Four-speaker independent validation: cap15 WER 75.00% vs cap20 79.44% for Gaussian hiss; uncertain CI. |
| 0 dB | 20 dB | Cap20 best mean holdout WER of the investigated values (48.39%). |
| +5 dB and above | 30 dB | Comfort *upper bound*, not proven globally better WRR: cap20 vs cap30 WER 21.37% vs 20.97%; ordering reverses by noise spectrum. The 20-dB alternative remains worth listening to. |

These are **post-model magnitude floors** analysed at 16 kHz with 32-ms windows / 8-ms hops; they are not trainable neural parameters, not a default live-radio SNR estimator, and not an instruction to suppress all speech by the indicated level. Their application is implemented in `suppression_policy.py` and used by both validation scoring and both stock/fine-tuned ONNX paths. **No time-domain dry mix is used.** `predict_onnx.py --cap-policy none` is available for an explicit *uncapped ablation*, not as the primary study. At very low SNR the cap15 extrapolation needs actual independent listening validation. Neither conventional DSP prefiltering nor an aggressive global cap35 is part of the default DPDF comparison.

The test scorer now **removes the declared noise-only pre-roll before ASR** and explicitly resamples 8→16 kHz. Older raw WER outputs that included the pre-roll must be treated as superseded and rescored under this corrected protocol for a matched comparison. `compare_asr.py` writes `weighted_WRR_summary.csv`, `pooled_by_snr.csv` and `paired_delta_bootstrap.csv`. All comparisons are strictly paired within their speaker and noise condition; any confidence intervals are exploratory across eight speaker clusters.

**Execution status:** The source corpus and the independent validation/test sets were generated, code and component tests run, and a 32-file **stock pretrained DPDFNet-2 ONNX** reference rendered. The real PyTorch publisher checkpoints for DPDFNet-2 and -8 are not present in the ChatGPT runtime and could not be downloaded here. As a result there are **no newly fine-tuned DPDFNet-2 or -8 weights yet**. This code must not be presented as completed training; run `SOURCE_ROOT=... bash run_laptop.sh` on the laptop with network access to retrieve verified publisher weights and execute the complete two-model regimen.

### Measured stock-model validation WRR (independent of the final test speakers)

Using the local published DPDFNet-2 **ONNX** model on 8 train-validation speakers, 549 reference words per SNR, with Whisper base.en and the noise-only pre-roll excluded, measured stock WRR was **4.37%, 20.77%, 54.64%, 73.77%** at −10/−5/0/+5 dB *uncapped*, compared with **3.64%, 18.58%, 52.46%, 75.23%** after applying the frozen 15/15/20/30-dB suppression ceilings. Using the predeclared 0.30/0.30/0.25/0.15 SNR weights gives **32.27% uncapped** and **31.07% capped stock WRR**. WER, substitutions, deletions and insertions are recorded separately in `results/VALIDATION_STOCK_WRR_REPORT.md` and its companion CSV. These are **not a training result** and cannot establish the DPDFNet-8 baseline. The PyTorch stock model will also be validated at run start; its own WRR is saved in `pretrained_validation_wrr.json`, then each epoch records changes in percentage points relative to this same-backend baseline. The local ONNX frontend reproduction was not fully parity-verified against CEVA's reference backend.

The report highlights that **a maximum attenuation ceiling does not imply the best-WRR setting is to apply that entire ceiling**. The earlier suppression values remain upper-bound research candidates, not proof that every input benefits from the maximum attenuation. Hold the ceiling protocol fixed during model comparisons, then use fresh separate recordings and validation to determine whether weaker allowed settings are preferable. Do not tune the ceiling against the final test set after observing it.