# Reproducible SSB Speech Lab ASR installation

This installer reproduces the **ASR recognizer configuration** used for the October 31, 2026 DPDFNet-2 evaluation. It does not install, retrain, or contain DPDFNet-2 checkpoints.

## Inputs and provenance

- Recognition engine: `Systran/faster-whisper-base.en` (CTranslate2, English only)
- CPU, INT8, four threads; English, beam=5, temperature=0, VAD disabled, previous-text conditioning disabled.
- Resample WAV audio to 16 kHz using SciPy polyphase resampling. No input loudness normalization.
- Package versions are taken **exactly** from `DPDF_ASR_Evaluation_20261031(1).zip/asr_results/environment.json`.
- SHA-256 checksums for all four ASR model files are taken from `.../asr_results/model_files.json`. Installer **fails** on model-file mismatch rather than silently replacing the original model.

## Install on a Mac or Linux computer with internet access

Requires Python 3.11+ (plus working pip/venv).

```bash
cd SSB_ASR_Install_20261031
chmod +x *.sh
./install_asr.sh
.venv/bin/python transcribe_batch.py /path/to/audio_wavs --output transcripts.csv
```

The installer creates a private virtual environment, installs pinned packages, downloads the approximately 145 MB Whisper model, checks hashes, and tests loading the model. Download and installation **require internet**; model weights and wheels are **not included in this ZIP**.

## Prepare an offline installation

On a computer with internet connectivity, running the same operating system, CPU architecture, and Python version as your offline target:

```bash
./prepare_offline_bundle.sh
```

Copy the *entire resulting directory* including `wheelhouse/` and `asr_model/` to the offline target, then:

```bash
./install_asr.sh --offline
```

A wheelhouse built on macOS is generally not suitable for Linux, and vice versa. Do not commit `.venv/`, `asr_model/`, or the platform-dependent `wheelhouse/` to a source-code repository unless explicitly desired. See `.gitignore`.

## Compare DPDF against the front-end

Run `transcribe_batch.py` on folders containing original noisy, front-end-only, and front-end-plus-DPDF outputs, with identical test utterances and the clean recordings. Score transcripts against a *single* reference per utterance (human reference preferred; otherwise clean-voice ASR with its limitations). Calculate word F1 for each processing condition; front-end F1 is the denominator for **100 × (DPDF F1 / front-end F1)**, which may exceed 100%. Also report WER/insertions/deletions/substitutions and incremental noise attenuation. Never substitute the original-noisy condition for front-end-only.

The full DPDF comparison additionally requires matching current front-end WAVs and DPDF model outputs at alpha=0.95 and alternative attack/retention/recovery settings. Installing the recognizer does not produce those missing enhanced audio files.

## Troubleshooting

- `Could not find ...` or DNS error: check internet reachability to `pypi.org` and `huggingface.co`.
- `MISMATCH model.bin`: model bytes do not match the original ASR evaluation; inspect your model source/revision; do not bypass this guard for controlled comparisons.
- `No module named venv`: install appropriate system Python support.
- `ctranslate2` wheel unavailable: ensure your Python/OS/CPU combination is supported by the pinned release; use a compatible Python version on a connected machine.

## Upstream sources

- https://pypi.org/project/faster-whisper/1.2.1/
- https://github.com/SYSTRAN/faster-whisper
- https://huggingface.co/Systran/faster-whisper-base.en

No third-party model weights or PyPI wheel files are redistributed in this repository package.
