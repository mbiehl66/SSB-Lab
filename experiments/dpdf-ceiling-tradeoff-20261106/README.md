# DPDF suppression-ceiling / conventional-filter SNR trade-off experiment

Date: 2026-11-06. *No changes made to live SSB Speech Lab controls.*

## Question

At ordinary SSB receiver-like Gaussian noise levels, which experimental DPDFNet-2 post-model attenuation ceiling optimizes transcript WER versus noise-only attenuation? Can a low-mask conventional front end improve the DPDF WER-to-noise trade-off? The previously observed 5/30/65 conventional setting is retained only as a distortion control.

## Design

- LibriSpeech dev-clean (16 kHz) **new speakers**: development 2412, 2803, 3000, 3081; reserved confirmation 3170, 3536, 3752, 3853. All separate from the earlier 12-speaker validation cohort, with no speaker overlap between development and validation.
- Known text for each target, 10 seconds of same-speaker warm-up plus 2 seconds of initial noise-only input. Score the separate target utterance only, beginning at 12 seconds.
- Speech and noise *once* band-limited to 250–2950 Hz (2.7-kHz SSB), then mixed at exact scored-region RMS SNR. No additional receiver front end, notch, or blanker. One deterministic white Gaussian noise realization per speaker, scaled across SNR. Validation also includes independent colored Gaussian noise with a spectral amplitude slope proportional to f^-0.35.
- SNR anchors -5, 0 and +5 dB. Avoid claiming to test intermediate or more extreme SNRs unless separate rows are present.
- Compare raw/unfiltered WER, direct DPDFNet-2 at **15, 20, 25, 30, 35 dB** post-model attenuation floors, conventional filter only (Wiener/mask/spectral = 0/5/35, 0/10/45, 5/15/25, 5/30/65) and conventional→DPDF with 20 dB ceiling (plus 25 dB for two low-mask variants) on development speakers. Validation compares the frozen development choice against direct DPDF across the ceiling grid and 0/5/35→DPDF/20 control.
- Fixed 8-kHz ONNX DPDFNet-2 model with experimentally measured alignment delay (typically 40 ms), no dry/wet mix. Parameter *caps* are experimental STFT magnitude floors imposed on DPDF output; **not native DPDF suppression settings** and not necessarily portable to the live app.
- Whisper base.en from the supplied offline Faster-Whisper model. Primary endpoint pooled WER from full official reference texts; additional signal metrics: noise-only RMS attenuation (0.5–2.0 seconds) and clean-reference SI-SDR. ASR insertion errors are retained; WER above 100% is possible. No subjective quality measurements are claimed.

## Selection and validation

Select configurations *only from development speakers*, then save `frozen.json` before any validation. For SNR <= 0 dB choose the lowest development WER, allowing a one-word near-tie to prefer additional quiet-region attenuation. For +5 dB maximize attenuation subject to WER no more than 2 percentage points above unfiltered baseline **and** no more than 3 percentage points above the best direct-DPDF WER; if none satisfies both, choose the direct-DPDF WER minimum. An admissible hybrid need not be chosen if its advantage is within sampling uncertainty; assess against independently held-out speakers.

These are exploratory cutoffs for engineering decisions, not a formal non-inferiority clinical trial. Validation speaker counts and word counts are small, so provide speaker-cluster uncertainty and do not claim universal or production-ready superiority.

## Reproducibility

Run `python run_cap_tradeoff.py --phase extract` to extract only selected utterances from `/mnt/data/dev-clean.tar.gz`, with original LibriSpeech official transcripts. The CLI supports `--phase development --noise white` and `--phase validation --noise both`. Outputs are fsync'd per-result JSON files in `records/{phase}/` with atomic replacement; `analyze.py` consolidates and validates them into CSV. This avoids interrupted/overwritten CSV problems encountered early in the experiment; no results are invented or interpolated. The initial partial CSV recovery is kept in `dev_partial_snapshot.csv` solely as a troubleshooting audit.

All input audio, pretrained ASR weights, model checkpoints, extracted LibriSpeech corpus, and noise realizations remain outside GitHub; do not commit copyrighted corpus audio or trained model weights. Main code depends on SSB Lab's reproducible DSP code at `/mnt/data/ssb_radio_20261105/`, or equivalent previously archived project modules.

### Portable command-line invocation

This package includes source-only `deps/{run_dpdf_asr.py,measure_cf.py,broadband_chain.py}` copied from the previously validated SSB Lab experiment. Run in a Python environment with installed `dpdfnet`, `onnxruntime`, `faster-whisper`, `numpy`, `scipy`, `soundfile`, and provide full paths to your own pre-existing offline model and original source archive:

```bash
export SSB_LIBRISPEECH_ARCHIVE=/path/to/dev-clean.tar.gz
export SSB_DPDF_MODEL=/path/to/dpdfnet2_8khz.onnx
export SSB_WHISPER_MODEL_DIR=/path/to/whisper_base_en
python run_cap_tradeoff.py --phase extract
python run_cap_tradeoff.py --phase development --noise white
python analyze.py development  # creates frozen.json
python run_cap_tradeoff.py --phase validation --noise both
python validate_report.py
```

No neural model weights, Whisper model, LibriSpeech audio, or extracted per-speaker input clips are embedded in the distributed Git repository.