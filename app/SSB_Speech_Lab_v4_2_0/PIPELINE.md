# SSB Speech Lab v4.3.01 — modular audio pipeline

## Design goal

v4.3.01 adds digital modes (built-in CW, external decoders, flrig PTT, RumLogNG logging) on a separate branch; v4.2.4 adds USB/LSB/Auto IF sideband selection with round-IF snapping and a drift-following solar comb tracker; v4.2.3 changes the interface layout (separate Display and Bandpass boxes, Noise blanking box, meters under the S/N bar) and the IF decoder now estimates the IF carrier from the raw USB spectrum instead of assuming 12 kHz. The audio DSP chain, worklet names, graph ports and control messages are otherwise unchanged. v4.2.2 derives from v4.2.1, 4.2.0 and 4.1.4, preserving worklet modularity, the Contest/Casual graph and CNN-GRU v7 VAD. v4.2.2 sets the measured conventional chain order (mask -> spectral -> multi-frame at 50/25/10), adds the stacked S-meter and in-band S/N meters under the spectrum, and removes the SNR-calibrated strength table, which measured worse than the fixed level-4 setting at -10 dB. All real-time worklet names, graph ports, and UI control messages remain unchanged. The primary purpose is to let future work target one subsystem without editing all worklets.

## Runtime signal graph (maintained by interface.html)

Radio/file capture → optional IF demodulation → impulse blanker → input bandpass → adaptive/notch interference control → conventional *or* neural suppression → shared output RMS/ALC and limiter → **same** output bandpass → audible speaker samples.

* A/B and neural dry/wet channels are timestamp-aligned in the neural stage.
* The unenhanced reference and neural output enter the shared output processor on two channels.
* VAD audio is sent asynchronously to speech_vad.py, and guides conventional noise PSD estimation and shared output gain confidence. No inference happens on the real-time audio thread.
* The spectrum receives raw radio input and the final output worklet signal (before the computer's hardware volume adjustment).

## Maintained source modules

| Source | Owns | Change here for... |
| --- | --- | --- |
| `modules/noise_blanking.js`, `modules/burst_blanker_v2.js`, `modules/adaptive_ring_blanker_v3.js` | Classic zero-delay blanker and evaluated v3 12-ms dual-lane burst repair + ringing-template tracking in shared front end | blanker threshold logic / impulse handling |
| `modules/interference_suppression.js` | Audio bandpass, biquad/notch definitions, neural and shared receiver front-end | narrow interference removal, filter roll-offs |
| `modules/conventional_suppression.js` | FFT, Wiener/mask/spectral frame processing, noise PSD and VAD guidance | conventional NR and speech preservation |
| `modules/neural_suppression.js` | Neural packet queue, A/B alignment, input peak guard, blending, fallback and metrics | DPDFNet-8/RNNoise real-time delivery issues |
| `modules/rms.js` | Speech-aware/classic output RMS, level target, peak safety and matching final bandpass | audible gain and limiting |
| `processors/live_controller.js` | Conventional audio-port orchestration, message forwarding, stage ordering and gate | conventional sequence and routing |
| `processors/front_controller.js` | Registers receiver front-end AudioWorklet | public front-end name only |
| `processors/neural_controller.js` | Registers neural AudioWorklet | public neural name only |
| `processors/output_controller.js` | Registers shared RMS AudioWorklet | public output name only |
| `interface.html` | Main app graph wiring, engine selection, VAD control and UI | high-level flow between stages |
| `neural_stream.py` | Python neural model inference/resampling backend | model output continuity, resampling and CPU timing |
| `broadband_chain.py`, `dsp.py` | Offline conventional DSP | offline algorithms |
| `speech_vad.py` | Python WebRTC VAD | classifier behaviour |
| `speech_alc.py`, `level_restore.py` | Offline gain/normalization | offline level matching |

## Build and backwards compatibility

**Edit source under modules/ or processors/ only.** After editing, run:

```sh
python3 build_worklets.py
python3 build_worklets.py --check
```

The build tool deterministically concatenates the modules into **four standalone AudioWorklet deployment files** (`front_end_worklet.js`, `live_worklet.js`, `neural_worklet.js`, `output_worklet.js`). These generated files are served to browsers unchanged using the existing HTTP routes. There are **no new HTTP requests or asynchronous imports** in the realtime audio path. Adaptive blanker v3, when explicitly selected, adds **12 ms (576 samples) of receiver lookahead** at 48 kHz; Classic and Contest add no blanker lookahead. Existing Node VM and browser clients therefore continue to use the same worklet names.

Developer regression tests are maintained outside the end-user distribution. Before deployment, verify generated worklets with `python3 build_worklets.py --check`.

**Implementation boundary:** `processors/live_controller.js` still handles per-sample routing, gate operation and parameter messages; it delegates the costly STFT operation to `modules/conventional_suppression.js`. The neural packet engine and output RMS processor classes are wholly defined in their subsystem modules. This is an internal source modularization, not a redesign of the audio graph or an algorithmic improvement.
