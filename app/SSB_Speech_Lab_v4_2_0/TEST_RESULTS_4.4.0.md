# SSB Speech Lab 4.4.0 — test results (2026-11-15)

Environment: macOS arm64, Python 3.12, `dpdfnet` 0.6.0, DPDFNet-8 16 kHz and
8 kHz models. Objective measurements only; no on-air listening test was run
for the output-boost guard.

## DPDFNeural resampling

`dpdfnet.StreamEnhancer` resampled every 20 ms chunk with stateless
`librosa.resample`. The app now uses a 255-tap Kaiser FIR with continuous
state in both directions.

Clean LibriSpeech speech, 48 kHz, 6 s:

| Path | RMS error vs input | Correlation | Added 4–6 kHz | RTF |
|---|---:|---:|---:|---:|
| 16 kHz, old packetized | 9.8 ms | 0.9958 | −0.4 dB | 0.206 |
| 16 kHz, stateful FIR | 7.2 ms | 0.9976 | −0.2 dB | 0.221 |
| 8 kHz, old packetized | 19.7 ms | 0.9811 | −15.1 dB | 0.175 |
| 8 kHz, stateful FIR | 18.7 ms | 0.9831 | −88.8 dB | 0.191 |

The 8 kHz path no longer leaves 4–8 kHz resampling images. The 16 kHz path
removes the remaining added energy above 4 kHz.

Aliasing rejection of the FIR:

- 16 kHz model: 10–20 kHz input attenuated by 53–69 dB.
- 8 kHz model: 4 kHz input attenuated by 43.5 dB; 6–20 kHz by 52–73 dB.

Packet timing: 20/30/40 ms packets produced exactly 960/1440/1920 samples per
call with zero steady-state underflows; startup padding was 480 samples. The
HTTP backend returned model `DPDFNet-8 16 kHz` with 960-sample frames.

## 8 kHz versus 16 kHz at low SNR

Four LibriSpeech utterances, 6 s each, band-limited to 300–2700 Hz. Output SNR
against the clean reference after optimal scalar alignment.

| Noise | Input SNR | 8 kHz FIR | 16 kHz FIR |
|---|---:|---:|---:|
| Real radio static | −5 dB | 5.85 dB | 6.76 dB |
| Real radio static | 0 dB | 9.63 dB | 10.28 dB |
| White noise | −5 dB | 13.01 dB | 13.12 dB |
| White noise | 0 dB | 16.05 dB | 16.26 dB |

The 16 kHz model is retained. The 8 kHz variant is faster but still weaker on
real static and still adds energy in 3–3.4 kHz.

## Contest mode and UI

- Contest uses a 60 ms playback buffer with 20 ms packets.
- Buffer-only mode changes reuse the running model and retune the worklet delay
  live; only a packet-size change rebuilds the model.
- Worklet test: delay changed 120 → 60 → 120 ms (5760 → 2880 → 5760 samples)
  over 300 processed blocks with finite output.
- The conventional suppression panel remains visible in Contest when the
  Conventional engine is selected.
- Selecting DPDF in Contest no longer changes the listening mode; the button
  and millisecond readout stay in Contest.
- Inline UI JavaScript passes `node --check`; all five AudioWorklet bundles
  pass `build_worklets.py --check`.

## Output boost and distortion guard

- Default boost was 2.0× when introduced; it is now 1.5× in 4.5.0, inserted
  after the input/speaker level match and before the final safety limiter.
- Distortion detection uses final peak > 0.97 or limiter reduction < −0.5 dB.
- Mock detector test reduced the boost 2.0 → 1.9 → 1.8× and set the warning
  text; no live browser audio test was run for this stage.
- The warning replaces the RMS activity line with red, bold text.

## Checks

- `python -m py_compile` on the changed backend and bootstrap files.
- `build_worklets.py --check`.
- `node --check` on the inline interface script.
- HTTP `/api/version` and neural open/frame/close smoke test.
- No automated listening/WER evaluation was run for the output boost or the
  final UI layout.
