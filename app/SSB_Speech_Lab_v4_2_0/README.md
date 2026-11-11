# SSB Speech Lab 4.2.3 — distribution

**Start with `Update_or_Run_v4_2.command`** (the only `.command` file in this release).

## Install and run (macOS)

1. Extract the **entire** ZIP into a new writable directory. Leave the files and `modules/`, `processors/`, `models/` together.
2. Install Python 3.12 if your Mac does not already have a supported Python 3.10–3.13. Ensure internet access and sufficient disk space for PyTorch and neural model downloads.
3. Double-click **`Update_or_Run_v4_2.command`**. If Gatekeeper blocks it, use Finder's context menu **Open**; if executable permission is missing, run `chmod +x Update_or_Run_v4_2.command` in Terminal.
4. The launcher creates and maintains **only this folder's `.venv`**, installs core dependencies (including sounddevice for audio device capture), attempts RNNoise, DPDFNet-2, optional WebRTC VAD, and downloads DPDFNet-2 8 kHz weights. Subsequent launches reuse the local environment.
5. If a neural engine failed to install and internet access has been restored, run in Terminal from this directory: `./Update_or_Run_v4_2.command --retry-neural`. This retries the optional packages before opening the application. A failing optional package does not prevent the normal launcher from starting conventional DSP.

**What “update” means:** the launcher verifies and installs this release's *Python dependencies*, not updates of SSB Speech Lab's application source. It does not reuse other releases' `.venv` and does not require any earlier SSB Speech Lab folder. It does not bundle the Python interpreter, third-party packages, or neural weights: this is an **independently installable, online-first-setup distribution**, not an offline app bundle.

## Interface updates in 4.2.3

The display, bandpass controls, and receiver switches now appear in three separate panels. Impulse blanking, interference rejection, and solar-comb tracking use their existing audio controls and processing paths. Input and speaker output dBFS meters appear together below the input-level bar. These changes do not alter DSP algorithms or training weights.

## Features retained

- Modular receiver chain with conventional noise reduction, live audio/file input, browser real-time audio, and Contest/Casual modes.
- Exact evaluated adaptive blanker v3 (12 ms lookahead) in Casual, plus classic zero-lookahead blanker in Contest; blanking precedes bandpass filtering.
- Wiener / time-frequency / spectral sequence and the W5/T30/S65 listening profile; existing presets remain unchanged.
- CNN-GRU v7 VAD supported; the checkpoint is distributed separately and is not included in this code repository.
- RNNoise (standard pretrained model), and DPDFNet-2 8 kHz. Radio-trained RNNoise selection requires **external compatible weights and native model library**; none are bundled.

## Files and maintenance

`app.py` serves the interface and orchestrates processing. `engine.py`, `dsp.py`, and `broadband_chain.py` handle Python DSP. `modules/*.js` contains standalone algorithms; `processors/*.js` contains worklet controllers. The four generated `*_worklet.js` files must be retained because browsers load them directly. They can be verified or regenerated with `.venv/bin/python build_worklets.py --check` or `.venv/bin/python build_worklets.py`. See `PIPELINE.md` for the processing design.

The evaluation datasets, development tests, historical launchers, retired diagnostic scripts and old release documentation are **not** included in this end-user package. This cleanup does not change DSP processing algorithms. External testing on radio audio hardware and true round-trip latency measurement remain necessary.
