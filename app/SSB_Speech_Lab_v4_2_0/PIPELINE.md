# SSB Speech Lab v4.6.02 — modular audio pipeline

## Design goal

Each subsystem can be changed without editing the others. Worklet names, graph ports and control messages stay stable. Changes by version are in `CHANGELOG.md` and, up to 4.6.00, in the repository's `docs/APP_HISTORY.md`.

The conventional engine uses the soft spectral mask alone. The two-frame Wiener filter and the time-frequency mask remain in the source but are inactive. The neural engine uses the bundled 16 kHz DPDFNet-8 (default) or DPDFNet-2 model.

## Runtime signal graph (maintained by `ssb/interface/interface.html`)

Radio/file capture → optional IF demodulation → impulse blanker → input bandpass → adaptive/notch interference control → conventional *or* neural suppression → shared output RMS/ALC and limiter → **same** output bandpass → audible speaker samples.

* A/B and neural dry/wet channels are timestamp-aligned in the neural stage.
* The unenhanced reference and neural output enter the shared output processor on two channels.
* VAD audio is sent asynchronously to speech_vad.py, and guides conventional noise PSD estimation and shared output gain confidence. No inference happens on the real-time audio thread.
* The spectrum receives raw radio input and the final output worklet signal (before the computer's hardware volume adjustment).

## Maintained source modules

| Source | Owns | Change here for... |
| --- | --- | --- |
| `ssb/interference/noise_blanking.js`, `ssb/interference/burst_blanker_v2.js`, `ssb/interference/adaptive_ring_blanker_v3.js` | Classic zero-delay blanker and evaluated v3 12-ms dual-lane burst repair + ringing-template tracking in shared front end | blanker threshold logic / impulse handling |
| `ssb/interference/interference_suppression.js` | Audio bandpass, biquad/notch definitions, neural and shared receiver front-end | narrow interference removal, filter roll-offs |
| `ssb/suppression/cf/conventional_suppression.js` | FFT, Wiener/mask/spectral frame processing, noise PSD and VAD guidance | conventional NR and speech preservation |
| `ssb/suppression/neural/neural_suppression.js` | Neural packet queue, A/B alignment, input peak guard, blending, fallback and metrics | DPDFNet real-time delivery issues |
| `ssb/audio/rms.js` | Speech-aware/classic output RMS, level target, peak safety and matching final bandpass | audible gain and limiting |
| `ssb/suppression/cf/live_controller.js` | Conventional audio-port orchestration, message forwarding, stage ordering and gate | conventional sequence and routing |
| `ssb/interference/front_controller.js` | Registers receiver front-end AudioWorklet | public front-end name only |
| `ssb/suppression/neural/neural_controller.js` | Registers neural AudioWorklet | public neural name only |
| `ssb/audio/output_controller.js` | Registers shared RMS AudioWorklet | public output name only |
| `ssb/audio/managed_processor.js` | Stops retired processors; keeps silence out of the subnormal range | first in every bundle |
| `ssb/interface/interface.html` | Main app graph wiring, engine selection, VAD control and UI | high-level flow between stages |
| `ssb/suppression/neural/neural_stream.py` | Python neural model inference/resampling backend | model output continuity, resampling and CPU timing |
| `ssb/suppression/cf/broadband_chain.py`, `ssb/suppression/cf/dsp.py` | Offline conventional DSP | offline algorithms |
| `ssb/suppression/neural/speech_vad.py` | Python WebRTC VAD | classifier behaviour |
| `ssb/suppression/cf/speech_alc.py`, `ssb/suppression/cf/level_restore.py` | Offline gain/normalization | offline level matching |

## Build and backwards compatibility

**Edit the package sources under `ssb/` only.** After editing, run:

```sh
python3 build_worklets.py
python3 build_worklets.py --check
```

The build tool deterministically concatenates the package sources into **six standalone AudioWorklet deployment files** (`worklets/if_demod_worklet.js`, `worklets/front_end_worklet.js`, `worklets/live_worklet.js`, `worklets/neural_worklet.js`, `worklets/output_worklet.js`, `worklets/pcm_source_worklet.js`). These generated files are served to browsers unchanged using the existing HTTP routes. There are **no new HTTP requests or asynchronous imports** in the realtime audio path. Adaptive blanker v3, when explicitly selected, adds **12 ms (576 samples) of receiver lookahead** at 48 kHz; Classic and Contest add no blanker lookahead. Existing Node VM and browser clients therefore continue to use the same worklet names.

**WebAssembly kernel.** The per-sample loops and the CF frame run in WebAssembly, compiled from `ssb/kernel/kernel.c` and embedded in every bundle. The JavaScript classes keep the settings, messages, coefficients and rarely used options (MVDR, mask, multi-frame, CF gate, digital output matching), and their own loops remain the fallback for browsers without WebAssembly. Both must give the same samples: change them together, then run `python3 ssb/kernel/build_kernel.py` (needs clang and wasm-ld), `python3 build_worklets.py` and `node --test tests/kernel.test.cjs`. Users and CI do not need clang.

Developer regression tests are maintained outside the end-user distribution. Before deployment, verify generated worklets with `python3 build_worklets.py --check`.

**Implementation boundary:** `ssb/suppression/cf/live_controller.js` still handles per-sample routing, gate operation and parameter messages; it delegates the costly STFT operation to `ssb/suppression/cf/conventional_suppression.js`. The neural packet engine and output RMS processor classes are wholly defined in their subsystem modules. This is an internal source modularization, not a redesign of the audio graph or an algorithmic improvement.

## Shared residual interference path — 2026-12-24

The shared front end processes blanking and bandpass, then furnace, solar, AFN, manual and adjacent notches. Furnace analysis uses the demodulated input. Solar analysis taps the furnace output and AFN analysis taps the solar output. Both conventional and neural worklets expose these taps. Detector selection limits are independent and retiring states have separate capacity. The audible path stays at the context sample rate. At 48 kHz the furnace detector decimates its analysis input to 12 kHz. Other rates use the existing analyser fallback. See the changelog for validation scope.
