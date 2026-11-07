# SSB Speech Lab — genuine RNNoise / DPDF paired WER experiment

**7 November 2026.** The project owner supplied original RNNoise source (`rnnoise-main(2).zip`) and the Linux wheel for `pyrnnoise 0.4.5`. The wheel contains **`librnnoise.so` with pretrained native RNNoise model**, so no additional model weights are required. The numerical study uses the native Xiph RNNoise C model, loaded through `ctypes` with the same C entry points and PCM format as the wheel's `pyrnnoise.rnnoise` binding. It avoids the extra `audiolab` dependency required by the high-level `pyrnnoise` streaming wrapper.

## Conditions

* `unprocessed`: existing archived input audio, included unchanged in results.
* `dpdfnet2`: existing genuine ONNX results, included unchanged in results.
* `rn-stock`: genuine stock native RNNoise processing.
* `rn-fast-rise`: stock RNNoise plus a **post-output** onset-local spectral correction using gain estimates 20 ms ahead (future-gain retention 0.94). This is a gain-recovery/lookahead experiment, **not** a change to the network's native gain-smoothing coefficient.
* `rn-onset-floor`: stock RNNoise plus a **post-output** 0.32 minimum spectral gain for the first 50 ms after detected onset, tapered after 30 ms, within 400–3100 Hz. This reintroduces some input-frequency content locally; it is **not** a full-time dry/wet blend, nor a guaranteed speech-only recovery.

The onset detector requires rising RNNoise VAD probability (≥0.65 from ≤0.40) and an input amplitude rise relative to past noise. The detector is causal; the 40 ms centered STFT in the post-processing is not zero-latency. An implementation of `rn-fast-rise` would need at least **40 ms extra** buffering for analysis plus future gain; the floor at least **20 ms extra**, beyond RNNoise's native buffering. These variants target **Casual mode**, not low-latency Contest mode. No live app configuration has been changed.

The official `rnnoise-main/src/denoise.c` contains `g[i] = MAX16(g[i], .6f*st->lastg[i]);`. That limits **gain decreases** (increasing attenuation), not gain increases. The original code does **not** provide an adjustable attack parameter. For a future production implementation, moving the tested onset logic into the native band-gain path or training the network on speech onsets would be a separate engineering task.

## Reproduce from the supplied files

```bash
# Note: the exact wheel filename can contain '(1)' in the current workspace.
python install_native.py '/path/to/pyrnnoise-0.4.5-py3-none-manylinux1_x86_64.whl'
python -m unittest -v test_rn_variants.py test_integration.py
python run_threeway.py \
  --archive '/path/to/SSB_LibriSpeech_FLAC_part_04.zip' \
  --asr-model '/path/to/whisper_local' \
  --solar-path '/path/to/Solar noise 1a.mp4' \
  --previous '/path/to/original/per_clip_wer.csv' \
  --output results
python analyze.py
python noise_only_diagnostic.py
```

Required Python libraries: numpy, scipy, soundfile, faster-whisper, ctranslate2 and onnxruntime for the pretrained ASR; FFmpeg for solar MP4 decode; no PyTorch or custom RNNoise retraining. The original DPDF baseline was computed with the separate `dpdfnet` wrapper and user-provided ONNX model, and was reproduced before this experiment via `test_integration.py`. No pretrained weights or user-supplied speech audio are committed to GitHub.

The waveform preparation, speech excerpts, reference text, random seeds, and fixed ASR configuration are **identical** to the pilot in `experiments/rnnoise-dpdf-wer-pilot-20261106`. Input bandpass is applied once (300–3100 Hz); **all conventional noise suppressors are bypassed**. Three speakers, 536 reference words per SNR/noise condition; synthetic Gaussian noise and recorded solar installation noise, at SNR −10, −5, 0, +5 dB. SNR is full-recording RMS, not speech-active SNR. WER is `(S+D+I)/N`, including ASR hallucinations and insertions.

## Research status

See `REPORT.md` and `results/confirmed_pooled_wer.csv` for actual outcomes after successful execution. Parameters were fixed before the full run; no outcome-specific retuning. Results on three speakers are descriptive and not statistically powered. The noise-only diagnostic uses controlled synthesized Gaussian noise and nominal solar-installation noise, which may not be entirely free from speech. Do not promote a production preset on these results alone.