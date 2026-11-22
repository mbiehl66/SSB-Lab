# Digital-mode streaming filter benchmark — checkpoint provenance gate

**Status:** streaming harness smoke test succeeded; **trained-model accuracy results are not yet validated**.

The intended neural model is **DPDFNet-8 at 16 kHz, fine-tuned on SSB mixtures (the trained checkpoint, not stock `dpdfnet8`)**. A prior fine-tuning evaluation considered 250-step and 1000-step versions; the implemented trained checkpoint must be identified by its actual ONNX file and SHA-256 hash. The GitHub repository and current chat attachments did not contain that trained 16 kHz checkpoint when this audit was performed.

The experiment branch has been changed to **fail closed** unless `SSB_DPDF8_16K_TRAINED_ONNX` names an existing custom ONNX file. The app's Python `dpdfnet.StreamEnhancer(model='dpdfnet8', onnx_path=...)` API preserves model-specific streaming state and selects the trained weights by exact path. This is a test-branch change, not a production app change.

## Reproduction on a machine with the installed trained checkpoint

From `app/SSB_Speech_Lab_v4_2_0` in this branch, with the app's normal Python/Node environments and a SHA-verified background recording:

```sh
export SSB_DPDF8_16K_TRAINED_ONNX="/absolute/path/to/ACTUAL_TRAINED_DPDFNET8_16K.onnx"
python3 build_worklets.py --check
python3 tests/benchmark_worklet_streaming_digital_20261122.py --mode BPSK31 --engine dpdfnet --hf /path/to/hf.wav --out /path/to/bpsk31.json
python3 tests/benchmark_worklet_streaming_digital_20261122.py --mode QPSK31 --engine dpdfnet --hf /path/to/hf.wav --out /path/to/qpsk31.json
python3 tests/benchmark_worklet_streaming_digital_20261122.py --mode RTTY --engine dpdfnet --hf /path/to/hf.wav --out /path/to/rtty.json
```

All of these use the application-generated streaming AudioWorklets with 128-sample render quanta at 48 kHz, the stateful 20 ms neural backend, and the application's digital decoders. They compare bandpass-only, conventional presets 2/3, and 60/80/95/100% wet neural, with/without bandpass, including early-character errors, remainder errors and RTTY noise-only false outputs. The sample background is <https://w6iwi.org/rtty/audio/websdr_recording_2022-03-15T05_45_16Z_7086.0kHz.wav> with SHA-256 `2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6`.

## Results not to use

Earlier CI runs on this branch used the pretrained RNNoise or the stock DPDFNet 8 kHz / 16 kHz model, depending on commit. They **do not measure the trained 16 kHz model**, and must not be interpreted as evidence for its optimum wet ratio. The clean BPSK31 RNNoise smoke result is irrelevant to the selected model. No production neural- or conventional-filter defaults were changed.
