# DeepCW model files

Vendored from [`e04/deepcw-engine`](https://github.com/e04/deepcw-engine) at
commit `79104fbe1ea0abd09eb27c6ebf9c6bab364d0d7f`, MIT licensed. The streaming
posterior stitcher and multi-channel detector are ported from
[`e04/web-deep-cw-decoder`](https://github.com/e04/web-deep-cw-decoder) at
commit `f3bea57f7ccb2aa817b7810a20bd60bb85087edb`, also MIT licensed.

| File | SHA-256 |
|---|---|
| `model.onnx` | `cd5ee38106348ad86a8f2d40ef1ce7dccea0d7f7fbfd0f2dee0fd1a8a28773ae` |
| `model_narrow.onnx` | `fc80c4baec72d756af1dbce9b70357a731b0b1a6b8306815bcfc61b6403c46e5` |
| `model.onnx.json` | `4e7729dcc64c2a208deb28beac4ded55632d11cb70337a9c0ddce523e73bdd9c` |
| `model_narrow.onnx.json` | `83f0a2e9458c3e71e88652a6d257af4616e9c5a046e1305c32ce97cba9835d59` |

The files declare ONNX IR version 10. `deepcw.py` relabels them as version 9 in
memory, because ONNX Runtime 1.16.3 (macOS 10.15) reads nothing newer.

## Model contract

- Input rate: 3200 Hz mono.
- STFT: 256-point FFT, Hann window, hop 48 samples, 65 frequency bins covering
  400–1200 Hz (12.5 Hz per bin), input tensor `[1, 1, time, 65]`.
- Normalisation: `noise_q90_log1p`.
- Output: `log_probs` shaped `[1, time*2, 42]`, CTC blank index 41, vocabulary
  in the sibling JSON file.

The wide model is translation-invariant over its 400–1200 Hz band. The narrow
model expects a single carrier at 800 Hz, so multi-channel decoding extracts
three bins around `round(carrierHz / 12.5)` and places them at 787.5, 800, and
812.5 Hz. Do not feed an unshifted wide spectrogram to the narrow model.
