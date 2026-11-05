# Confirmatory test: white and colored noise at 2.7 kHz

**Status:** Completed independent 12-speaker *synthetic-noise* evaluation. Please read [`REPORT.md`](REPORT.md) for measured WER and limitations. **No real-radio background was independently verified as speech-free or used.**

## Setup

Use the same application conventional filtering implementation (`broadband_chain.py`), plus Python, NumPy, SciPy, SoundFile, dpdfnet 0.6.0, ONNX Runtime, Faster-Whisper 1.2.1, and pandas. The project contains the offline DPDFNet-2 8 kHz model and Faster Whisper model. The source LibriSpeech `dev-clean.tar.gz` and the model binaries are external to the Git repository and this ZIP. `deps/` contains the exact measured offline CF and DPDF scripts.

Generate all target/warm-up source utterances from `dev-clean.tar.gz`, which the user has already supplied:

```bash
python extract_speakers.py --tar /path/to/dev-clean.tar.gz --out ./source
python audit.py --data-only
```

Run the two exact-SNR noise families. The prechosen paths are coded into `run_confirmatory.py`. Do **not** choose parameters based on the confirmation output before claiming held-out validity:

```bash
python run_confirmatory.py --noise white --snrs -5 0 5 --dpdf /path/to/dpdfnet2_8khz.onnx --whisper /path/to/whisper_model
SSB_CONFIRM_METHODS=raw,direct20,light20 python run_confirmatory.py --noise colored --snrs -5 0 5 --dpdf /path/to/dpdfnet2_8khz.onnx --whisper /path/to/whisper_model
python audit.py
python analyze.py
python analyze_pooled.py
```

The archive includes canonical merged results in `results/all_results.csv` with full hypotheses. CSVs are human-readable, no hidden database. The folder `listening/` can be extracted and opened locally using `index.html` with no external internet or web server. All listening clips are lossless, fixed gain per speaker and SNR.

**Speaker clustering:** 12 speakers, 412 distinct reference words each SNR; two noise families give 824 scored word instances, not 24 independent voices. Speaker-disjoint from the original six-voice bandwidth study. Do not interpret as an externally representative amateur-radio listening test.