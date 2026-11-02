# Optional radio-trained RNNoise weights

Standard pretrained RNNoise needs no additional model file beyond the existing `pyrnnoise` runtime.

To enable **Radio-trained**, provide **actual radio-trained** weights in the *native RNNoise `weights_blob.bin` format*, named `rnnoise_radio.bin` here, and a compatible `librnnoise.dylib` in this folder (or use the `SSB_RNNOISE_LIB` absolute-path environment variable). The model must match the library's expected architecture and RNNoise C ABI (48 kHz; 480-sample frames). Restart the application and use the model-status check.

The VAD `.pt` checkpoint is **not** an RNNoise denoising model and cannot be renamed or used as one. No radio-trained weights are included. No fallback from radio-trained to pretrained occurs if model loading fails.

The radio-trained inference path and errors are covered by mock tests. Audio fidelity with a real radio-trained model has **not** been verified here.
