# VAD model preservation and comparison — 2026-11-30

The exact original v7 CNN-GRU and normalized v12 checkpoints are archived here for future training. No retraining or quantization was used for ONNX conversion. Runtime copies of the ONNX graphs will be distributed separately from these research artifacts.

| File | SHA-256 |
|---|---|
| vad_v7_cnn_gru.pt | e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0 |
| vad_v12_norm.pt | 4e4c99475f4a06bab4df27ab5672ac3fd1bdefa2c64f164a60a1b69a00b40605 |
| vad_v7_cnn_gru.onnx | 5cac9a49db3864ff3be339afce9cbd8cca476bd2dd05342d0a915c42e2faf39a |
| vad_v12_norm.onnx | 4377bb76467bba8c085bf6c21ac3e1a802fa97db5a06245ce0e484a904095acb |

ONNX opset 17: float32 input features [batch,129,frames], output last-frame sigmoid probability [batch]. v12 normalization remains outside the model: 400 ms causal EWMA power, -26 dBFS target, +/-12 dB gain limits. Both models evaluated on 4,995 actual radio frames each, with zero classification differences at thresholds 0.50 and 0.83. Maximum absolute probability error v7 1.9222498e-6, v12 approximately 6.3e-7. Standalone ONNX structural checker was unavailable; ONNX Runtime execution passed.

## Model selection decision

Retain v7 for general VAD and QSO evidence, v12 normalized for time-gate protection; preserve existing thresholds and hold times. Convert inference to ONNX, remove runtime PyTorch only after the runtime migration passes. Training remains outside the application.

The paired offline comparison used 8 LibriSpeech speakers (4 calibration, 4 test), 7 SNR levels (-20 to +10 dB in 5 dB steps), broadband Gaussian, solar and furnace noise; 168 conditions (84 per split). Calibrated raw thresholds v7 .44 and v12 .35. Held-out pooled speech recall 79.3% vs 51.0%, false positive rate 48.6% vs 23.0%. For a 1000 ms hold at threshold .83, speech protection 80.8% vs 41.8% and noise-only protection 50.0% vs 14.0%. At calibrated gate thresholds .20/.16 speech protection 94.1%/100% and noise-only protection 79.4%/91.7%. These results do not support replacing one model everywhere. The comparison uses synthetic mixtures and energy-based labels, few independent speakers and RFI recordings; no QSO-specific CF/DPDF comparison or live-radio validation. No production threshold change authorized.

Original v7 architecture retained for offline retraining. Source checkpoint provenance: earlier complete SSB application archive (v7) and user-supplied vad_v12_norm.pt (v12).
