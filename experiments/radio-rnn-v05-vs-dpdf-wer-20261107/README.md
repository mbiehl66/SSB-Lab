# SSB Radio RNN v0.4/v0.5 versus DPDFNet-2 — matched WER experiment

This archive contains the 7 November 2026 research experiment using the user's *actual* `radio_v04.pt` and `radio_v05.pt` checkpoints, rather than RNNoise proxies. The models are 8 kHz PyTorch GRU spectral-mask networks, distinct from Xiph RNNoise. The experiment compares them with unprocessed audio and the supplied DPDFNet-2 8 kHz ONNX checkpoint on exactly matched speech/noise mixtures. **No live application settings or original model weights were changed.**

## Files

- `REPORT.md`: protocol, results, interpretation, limitations.
- `compare_v05_wer.py`: exact paired inference and Whisper-based WER scoring, with raw/DPDF re-scored alongside Radio RNN.
- `analyze_results.py`, `make_report.py`: independent error count verification and reporting.
- `test_matched.py`: four validation tests for checkpoint, recurrent state, blend consistency, and archived-output reproducibility.
- `models/radio_v04.pt`, `models/radio_v05.pt`: original uploaded checkpoints.
- `upstream/radio_rnn.py`, `upstream/README_RESULTS.md`: model architecture and previous STOI-based experiment provenance.
- `baseline/benchmark.py`: source-clip, filter, noise-mixture and ASR protocol from previous SSB pilot.
- `results/all_paired_wer.csv`: all 162 ASR outputs, references, full hypotheses, S/D/I edit counts.
- `results/pooled_verified.csv`, `results/compact_comparison.csv`, `results/overall.csv`: consolidated WER.
- `results/manifest.json`: conditioning and checkpoint SHA-256 hashes.
- `gain_probe.py`, `gain_probe.log`: exploratory single-case fixed-output-gain test.
- Matched 60-second listening recordings are in a separately linked ZIP.

## Local reproduction

Requires Python with PyTorch, numpy, pandas, scipy, soundfile, dpdfnet==0.6.0, ONNX Runtime, faster-whisper==1.2.1, and ffmpeg. The scripts retain the mounted project's original `/mnt/data/` path defaults. Provide separately: `SSB_LibriSpeech_FLAC_part_04.zip`, `Solar noise 1a.mp4`, `dpdfnet2_8khz(1).onnx`, the local Faster-Whisper `base.en` model, and this archive's two checkpoints in the expected directory structure. Run the four tests before the full benchmark.

`python /mnt/data/radio_rnn_v05_eval/compare_v05_wer.py --output /mnt/data/radio_rnn_v05_eval/results`

The scored passages are previous project test samples, not an untouched external holdout. In particular, the Radio RNN models were trained with an additional front-end DSP chain; this experiment deliberately omits that chain to meet the direct-neural-processor comparison protocol. See `REPORT.md` before drawing general conclusions.