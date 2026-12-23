# Receiver spectrum tap validation — 2026-12-23

Application baseline and correction: main commit 12c87cfd8f590565bb998b41217802e7a87a9c69. Blue was the post-front-end enhancement reference (also in neural mode); the corrected display reads the common raw AF analyser. Green was and remains the output worklet measurement-only port 1, before headphone gain/limiting. No model, coefficient, filter order, meter reference or audio-path change. The separate application regression covers raw/processed values and routing in both branches.

## Acoustic check

Source: project-provided Solar noise 2a.mp4, SHA256 9bb453c355e3dc64269a309b7091dc723604a6a7b0e1eb39154986e29b7363b5. The 48 kHz mono signal was trimmed 50 ms each end and repeated with a 100 ms linear crossfade to 24 s, allowing tracker acquisition. Other receiver stages including bandpass, blanker, AFN, furnace, gate and output gain disabled to isolate the filters. Solar only uses the exact tracked SolarCombTracker and generated common front-end worklet; Blackman FFT32768, magnitude retention .55, nominal 100 ms scan, 80–3000 Hz, threshold 14, strength .95 and existing depth-priority 48-notch UI merge; tracker max 46 notches and 191 locked scans. DPDF-only uses both bundled trained 16 kHz model files verified against their exact Git blob SHA-1 values in results.json, native app backend at 48 kHz with 40 ms contiguous packets and no input guard, 95% wet, mild artifact low-pass blend, fixed alignment of 2174 samples inherited from the previous benchmark. Offline deterministic inference without browser transport timing, not a complete live-browser playback test. Both models ran to completion.

Welch PSD on seconds 8–22 (16384-sample FFT, 50% overlap) measured integrated 250–2950 Hz noise power. Twelve strongest input teeth selected at >=8 dB over median of surrounding +/- approximately 12–24 Hz bins, >=6 FFT bins apart. Compare same frequencies in each output (maximum within one bin of input tooth), and peak prominence relative to local flanks. Positive attenuation means reduced power. Local prominence may be negative when a notch drops below the flanks. No post hoc removal of plotted spikes.

| Mode | Total in-band attenuation dB | Median tooth attenuation dB | Median tooth prominence dB | Teeth still >=6 dB prominent |
|---|---:|---:|---:|---:|
| Input | 0 | 0 | 15.25 | 12/12 |
| Solar only | 5.40 | 19.77 | -2.84 | 2/12 |
| DPDF-2 only | 14.88 | 18.30 | 12.31 | 10/12 |
| DPDF-8 only | 16.68 | 19.47 | 14.40 | 10/12 |

DPDF lowers both teeth and neighboring noise, so persistent peaks remain distinct. Solar preferentially reduces teeth, but two strong teeth remain under these conditions; never cosmetically flatten surviving interference. The short repeated source is one recording, not independent observations. No speech or WRR was measured because this is a noise spectrum check rather than a speech-filter optimization. No new production algorithm adopted. Live source switching, hardware, and actual browser FFT readout remain to be confirmed by operator.

Reproduce using `python experiments/spectrum-tap-validation-20261223/validate.py /path/to/Solar-noise-2a.mp4 /tmp/spectrum-check` from repository root with NumPy, SciPy, ONNX Runtime, Node and ffmpeg. Tracked model hashes checked in output. The generated raw and filtered intermediates are not necessary to reproduce and are not committed.
