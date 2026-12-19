# Live MVDR candidate — 2026-12-19

Port of the fixed 50% three-frame MVDR from `software/ic7300-nr-mvdr` at `1dd31eb72892764f821b64dc713292de034c24fb`. Source experiments: `experiment/multiframe-wiener-20261217` at `3007340f181e9284bcc05349ff1fc73b1dc8f368`. The app keeps its existing 2048/1024 Hann FFT and quarter-window hop, FFT/IFFT, wet/dry, front end, gate and output stage. Covariance time constant 24 ms, 35% diagonal loading, 50% internal blend, two half-window-lag historical frames, normalized FFT power, six trailing approximately one-second block means. At 48 kHz the lag is 21.33/10.67 ms instead of 16 ms; at 44.1 kHz 23.22/11.61 ms. This preserves Hann correlation but is not exact radio geometry. Power and gain smoothing are compensated for hop duration. No extra FFT or lookahead. The 10-position candidate dial interpolates the symmetric radio exponent table from +14 to -14 dB labels, with 0 between 5 and 6; these are target labels, not automatic SNR switching. Existing spectral dial unchanged. Candidate opt-in, live receiver only; offline jobs still use their existing pipeline. No DPDF change. No default promotion because the radio experiments used a reconstructed baseline, not the application. No actual app WRR or HF/QSB validation performed in this port. Candidate ignores the legacy rapid-noise tracking/VAD adaptation settings and resets when toggled or NR/chain changes; allow several seconds to settle. 

Synthetic streaming regression executed against the updated full worklet in the local JavaScript execution environment (44.1/48 kHz; normal and contest; deterministic broadband noise and 750 Hz tone, bypass, silence, dynamic dial, toggle). Results below. These are acoustic smoke tests, not speech-recognition tests or real-time browser scheduling benchmarks.

```json
[
  {
    "fs": 44100,
    "low": false,
    "noise": [
      4.061717063001283,
      11.906820695929067,
      17.366172936582203,
      19.388870666496175
    ],
    "retainedTone": 0.9185668290020639,
    "bypassRms": 0,
    "latencyMs": 46
  },
  {
    "fs": 44100,
    "low": true,
    "noise": [
      4.5327896109795125,
      13.901129063269416,
      19.30074521561044,
      19.93599562745056
    ],
    "retainedTone": 0.9143594728368315,
    "bypassRms": 0,
    "latencyMs": 23
  },
  {
    "fs": 48000,
    "low": false,
    "noise": [
      4.113716845715795,
      12.143695185241725,
      17.670871826200624,
      19.527758615713896
    ],
    "retainedTone": 0.920203104625033,
    "bypassRms": 0,
    "latencyMs": 43
  },
  {
    "fs": 48000,
    "low": true,
    "noise": [
      4.553221758215438,
      14.045372241018033,
      19.43963117189682,
      19.96194483109849
    ],
    "retainedTone": 0.9202278122516253,
    "bypassRms": 0,
    "latencyMs": 21
  }
]
```
