# DPDFNet-8: connected temporal BPTT and fresh development cohort

**Experiment frozen 2026-11-09.** Do not reuse the earlier 40-case cohort for checkpoint selection. Do not use `test-clean.tar.gz` for tuning. DPDFNet-2 and continuity-trained DPDF-2 model 05 are frozen comparators.

## Rationale

The earlier 30-second passages carried a recurrent state but detached its *gradient every one second*. Testing an enlarged four-second scored tail did **not** lengthen the temporal gradient reach. This experiment changes the maximum connected gradient window to **two seconds (200 × 10-ms frames)**, while keeping the previous 30-second audio context, two-second training tail, original complex+magnitude loss, learning rate **3 × 10⁻⁶**, initial step-1 checkpoint and its AdamW moments, and deterministic second training sample fixed.

The model operates causally over the full passage without state resets. Frames 0–2800 run with no-gradient to establish 28 seconds of context, and frames 2801–3000 form **one connected 200-frame computation graph**. Activation checkpointing reduces memory consumption by recomputing activations; **it never calls `.detach()` inside that graph**. The computational cost is greater than the old method, especially on CPU. A two-second gradient horizon is still **not** equivalent to full 30-second BPTT; an appropriately equipped GPU is required to explore longer histories.

Prerequisites: Python 3.11+, `torch`, `numpy`, `scipy`, `soundfile`, `einops`, `librosa`, `onnxruntime`, `faster-whisper` and `ffmpeg` for data reconstruction. The packaged archived 30-second experiment requires the frozen `data/manifest.json` with the same hash as the step-1 checkpoint. If the full `data/clean/*.npy` data is absent, regenerate the 1,664 utterances using the ORIGINAL two Opus ZIP archives and four noise MP4s, all placed under `SSB_INPUT_ROOT`:

```sh
SSB_INPUT_ROOT=/path/to/original_inputs SSB_DATA_ROOT=./data python prepare_parallel.py
```

The frozen source and training manifest hashes are strictly validated; do not work around hash mismatches, because that would break the matched ablation. No original audio archive is duplicated in the delivery ZIP.

Commands from the kit root:

```sh
# CUDA if available (recommended for the 2-second connected gradient);
# the 4-GiB ChatGPT CPU container failed to complete this step.
python train_true2s_bptt.py \
  --fork runs/long8_monitor_20261109/snapshots/step0001.pt \
  --initial models/recovered8.pt \
  --manifest data/manifest.json \
  --output runs/true2s_from_step1_20261109 \
  --threads 1 --device cuda
```

The trainer refuses an output directory containing prior artifacts. Successful runs atomically save a PyTorch state dictionary, AdamW state, optimizer step number, source hashes, loss, SNR, gradient norm, memory, and BPTT settings. A **failed or timed-out execution is not a completed optimizer update**.

## Independent development validation v2

Source: user-supplied **LibriSpeech `dev-clean.tar.gz`**, not the existing Opus training corpus, old validation recordings, or reserved `test-clean`. Prior DPDFNet ceiling study speakers 2412, 2803, 3000, 3081, 3170, 3536, 3752 and 3853 are explicitly excluded. Eight additional voices are selected reproducibly using a frozen RNG seed **20261110**, before model evaluation:

**251, 422, 1272, 2428, 5338, 5895, 7976, 8842**.

Two original LibriSpeech utterances per speaker were selected deterministically and transcribed from their corresponding official `dev-clean` transcript files. Each speaker contributes exactly five fixed SNR mixtures: **−10, −5, 0, +5, +10 dB**. At every SNR, exactly two speakers use each noise family: white, colored, solar and furnace. The environmental solar/furnace **validation** recordings are disjoint from the **training** recordings but are the same recordings previously used in validation; therefore this establishes a new *speech-speaker* cohort, **not independent real-noise recordings**. Synthetic noise draws are new and seeded. All clips have a four-second noise-only pre-roll excluded from ASR.

Generation command:

```sh
python make_fresh_validation.py \
  --dev-clean /path/to/dev-clean.tar.gz \
  --training-manifest data/manifest.json \
  --output eval/fresh_dev_clean_40
```

The generated `evaluation_manifest.json` contains the full transcript, speaker IDs, SNRs, noise-family assignment, provenance hashes for every source utterance and output WAV, SNR-specific suppression ceilings, and the original five-SNR weights.

## Evaluation / checkpoint selection

The **primary metric remains WRR** = (N − S − D)/N, with weights **5%, 35%, 35%, 20%, 5%**. WER and insertion errors remain diagnostics only. Apply post-DPDF attenuation ceilings 15 / 15 / 20 / 30 / 30 dB respectively (−10 and +10 provisional), with no dry mix. Use Faster-Whisper `base.en`, beam size 2, VAD disabled, and four-second noise-only pre-roll excluded from transcription. The primary *trimmed* score drops the **single worst unchanged-stock result per SNR** for all models, identically; all **40 full-case results must also be reported**.

The offline Faster-Whisper model (`model_whisper/model.bin` and associated configuration) must be supplied separately from the previously provided `wisper.zip`; it is not included in this ZIP.

For each compared model, run this command **with the same manifest**, changing only `--onnx` and `--output`:

```sh
python evaluate_wrr.py --manifest eval/fresh_dev_clean_40/evaluation_manifest.json \
  --onnx models/stock8.onnx --asr model_whisper \
  --output runs/fresh_v2_stock
python evaluate_wrr.py --manifest eval/fresh_dev_clean_40/evaluation_manifest.json \
  --onnx runs/long8_monitor_20261109/step0001.onnx --asr model_whisper \
  --output runs/fresh_v2_step1
python monitor_generalization.py --stock runs/fresh_v2_stock \
  --candidate runs/fresh_v2_step1 --output reports/fresh_v2_step1_vs_stock.json
```

The new optimizer checkpoint must first be patched to ONNX and pass numerical parity testing, then evaluated **on the same 40 recordings**, with a complete paired comparison against stock and step 1. Do not select a checkpoint from a single favorable speaker. No new WRR improvement is claimed until this evaluation completes.

## Tests and acceptance

`python -m pytest -q tests` includes a numerical test that checkpointed and uninterrupted recurrent forward/backward passes yield the same parameter gradients across checkpoint segments. It also verifies that explicit recurrent-state detach *does* alter the gradient. Corpus tests verify speaker separation, SNR coverage, fixed transcripts and four-family balance.

**Acceptance:** positive trimmed weighted WRR gain on the fresh cohort over BOTH stock and the preserved step-1 checkpoint, accompanied by untrimmed and per-SNR results, then independent confirmation on untouched test speakers and real SSB radio noise. Retain full trace of all experiments to avoid optimistic model selection from repeated validation.

## Completed fresh-cohort finding (November 9, 2026)

The complete matched stock-versus-step-1 run returned **43.13% vs 42.45% full weighted WRR**, and **46.35% vs 45.47% fixed-trimmed weighted WRR**. Step 1 therefore **did not replicate its original-cohort WRR improvement** on these new speakers. The exploratory eight-speaker 95% bootstrap interval for the trimmed difference was **[−3.15,+1.34] pp**, spanning zero. This is not proof that stock is superior but it is a clear failure of the advancement criterion. Full details: `reports/FRESH_V2_FULL_COMPARISON_20261109.md`; all 80 per-clip recognition records are archived. No model has been deployed.