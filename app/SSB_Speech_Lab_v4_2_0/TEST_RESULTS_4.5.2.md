# SSB Speech Lab 4.5.2 — furnace noise tests (2026-11-15)

## Video

`noise_only/furnace 2026-11-15 at 11.12.20.mov` was extracted to 48 kHz mono.
The recording's energy is dominated by 12–20 kHz (−37 to −41 dB per Welch
band); the 0.3–3 kHz bands stay near −103 dB and do not change when the app
switches Off / Conventional / DPDFNet. The screen recording therefore appears
to contain room/microphone noise rather than the app's speaker output, so it
cannot prove whether the filters attenuate the receiver audio.

## Stationary furnace recording

`noise_only/Furnace 12.24.wav`, 16 kHz, 62.6 s, processed with
`level_match=False`:

| Processing | Output RMS vs input |
|---|---:|
| Bandpass only | −0.6 dB |
| Notch on | −0.6 dB |
| Conventional NR | −4.4 dB |
| Conventional NR + notch + blanker | −4.5 dB |
| DPDFNet-8 16 kHz | −78.4 dB |
| DPDFNet-8 8 kHz | −26.8 dB |

Notching and blanking do nothing because the furnace noise is continuous
broadband noise, not a tone or impulse train. DPDFNet is the effective stage.

## Output gate

The previous pause gate required `trustedSpeech`, so a noise-only input was
never gated. The output stage now detects a processed/reference gap greater
than 12 dB, closes a −30 dB gate after 450 ms, and reopens in about 12 ms at
speech onset. The input/speaker level matcher is held at unity during that
condition.

Worklet simulation with real DPDFNet-8 output:

- Furnace-only: dry RMS 0.00772 → output 0.0000025, **−69.7 dB**, gate −28.3 dB.
- Speech + furnace at 0 dB SNR: DPDF suppression stayed 2.2–3.5 dB, so the gate
  did not close and speech remained at the normal level.

## Limits

The video's audio track is not a reliable capture of the app speaker output.
The gate was tested in the output worklet and the model paths offline; an
operator listening test on the live receiver is still required.
