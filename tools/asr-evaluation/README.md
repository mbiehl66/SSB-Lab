# IF Audio Processing — project-local ASR component

**State:** Integration scripts and software tests prepared. **No ASR model weights are present in this package**. The hosted ChatGPT runtime cannot contact the Python package repository or Hugging Face, and Project files do not themselves create a persistent Python runtime. Thus this is NOT a completed ASR installation in ChatGPT.

### One-time installation, on a computer with Internet access

Extract this folder into the IF Audio Processing project. From Terminal on macOS/Linux:

```bash
cd IF_Audio_Processing_ASR_Project
bash install_asr.command
```

This creates `.venv/`, installs `faster-whisper`, downloads English `base.en` weights into `models/`, and checks the local weights actually load on CPU. This does **not** modify the SSB Speech Lab audio DSP application or change any speech processing defaults. For a larger English model, run `ASR_MODEL=small.en bash install_asr.command` (slower CPU and larger download). For deterministic comparisons use the same ASR model/configuration for every candidate.

### Verification

```bash
.venv/bin/python verify_asr.py --model base.en --smoke-wav /path/to/natural_speech.wav
```

`verify_asr.py` must print a real transcript to count as an actual ASR installation. Checking Python dependencies alone is insufficient.

### Batch evaluation

Create a CSV next to the matched files containing (at minimum) `clip_id`, `clean_wav` or `reference_text`, and the available variants `original_wav`, `frontend_wav`, `stock_wav`, `pilot_wav`. Optional: `speaker_id`, `snr_db`, `split`. Paths are relative to the CSV directory. Do not label raw audio as the frontend output. Exclude train and validation rows.

```bash
.venv/bin/python asr_pipeline.py experiment_manifest.csv --model base.en --out results/experiment1
```

Outputs: `asr_transcripts.csv` (compatible with the project joint report), `asr_per_clip.csv` (WER, word accuracy, relative-to-frontend accuracy), `asr_by_snr.csv`.

**Primary ASR comparator:** word accuracy of post-front-end audio = 100%; candidate/front-end ratios may exceed 100%. Ratios are undefined if baseline accuracy <= 0. Word accuracy = 100 × (1 − WER); it can be negative for severe insertion errors. With no human transcription, the clean-file transcription is **ASR pseudo-reference**, not human verified WER. Report reference type with every result. Use word-error numerator/denominator aggregation where the test design requires pooled WER, rather than only averaging clip WER.

**Noise suppression:** measure attenuation from aligned audio using `report_asr_noise.py` in the existing RNNoise evaluation package. Noise-only attenuation is not the same as true SNR improvement. Do not present noise figures from DPDF samples as RNNoise results. Avoid choosing a neural filter solely from suppression—report ASR and noise numbers jointly.

### Important limitation: ChatGPT Project permanence

A ChatGPT Project can retain this ZIP when attached to its files, but this does **not** make the virtual environment or downloaded weights persist in future chat execution environments. To reuse the actual ASR model in other sessions, store the downloaded model weights with the project files or maintain a persistent local runtime. An installation completed on your Mac is persistent on your Mac, not automatically on ChatGPT servers.
