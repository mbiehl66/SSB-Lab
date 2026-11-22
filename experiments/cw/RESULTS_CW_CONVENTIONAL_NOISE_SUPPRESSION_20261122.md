# DeepCW conventional noise suppressors: measured two-operator decoding (2026-11-22)

**Status:** 96 successful tests, using actual bundled DeepCW multi (CNN+CTC). Experiment branch only; production decoder and main branch not changed.

**Workflow:** https://github.com/mbiehl66/SSB-Lab/actions/runs/45041940091

**Code:** [cw_noise_suppression.py](cw_noise_suppression.py). Full individual decoded texts, channel-open events, CER and paired conditions are included in workflow artifact `deepcw-conventional-suppression` (JSONL plus grouped JSON).

## Design

- A/B/A/B **nonoverlapping** CW exchange at 23 WPM; carrier A at 700 Hz, B offset by +25, +60, or +100 Hz; same 31-character normalized reference across each condition.
- Receiver-like Gaussian noise in 180–1800 Hz added at two whole-clip RMS SNR labels (−8, 0 dB); **two independent seeds**, 11 and 23. These are not calibrated Eb/N0.
- Eight preprocessing profiles, all compared with matched identical waveforms per seed/offset/SNR cell.
- `raw` means unprocessed input to bundled DeepCW multi; `spectral`, `mask`, and `multi` are the **actual SSB Lab offline `ssb.suppression.cf.broadband_chain.run_chain`** stages, each evaluated at intensity 0.25 or 0.55; additional `spectral` + `mask` at 0.25.
- Channel detection/tracking unchanged (candidate separation floor 50 Hz). No temporary threshold changes in this experiment.
- Outcome: total Levenshtein character edits per A/B station, after stripping spaces/punctuation; channel transcript mapped to its nearest nominal carrier. Original 25 Hz offset is itself challenging for current tracker.
- **Not tested**: deployed live AudioWorklet chain/latency, trained RNNoise, DPDFNet, blanker, automatic notch, real reference-transcribed off-air CW, fading, irregular keying or impulsive noise. Speech-oriented STFT filters should be treated as experimental for CW.

## Aggregate mean CER: 12 paired cells per filter

| Input preprocessing | Mean CER | Filter − raw (percentage points) |
|---|---:|---:|
| None (raw) | **22.85%** | 0.00 |
| Spectral subtraction .25 | 23.12% | +0.27 |
| Spectral subtraction .55 | 27.42% | +4.57 |
| Estimated soft mask .25 | 26.34% | +3.49 |
| Estimated soft mask .55 | 23.12% | +0.27 |
| Multi-frame Wiener .25 | 25.81% | +2.96 |
| Multi-frame Wiener .55 | 23.39% | +0.54 |
| Spectral .25 then mask .25 | 23.66% | +0.81 |

**Interpretation:** No conventional suppressor consistently beats raw across the tested two-station CW conditions; do not set any tested profile as a global CW default. The minuscule 0.27 pp deltas are not meaningful with only 2 noise seeds. This does not establish that all filtering always harms CW.

## Conditional improvements and regressions

- At 60 Hz offset, 0 dB SNR: raw CER 16.13%, spectral .25 6.45%, mask .55 6.45%. But at 100 Hz offset, 0 dB: spectral .25 worsens CER from 16.13% to 22.58%; mask .55 also worsens to 22.58%.
- At 25 Hz offset, 0 dB: raw 33.87%; spectral .25 and .55 each 38.71%. The close-offset acquisition/identity bottleneck is not solved by extra spectral suppression.
- At −8 dB and 100 Hz offset: raw 16.13%; most filters unchanged, spectral .55 worsens to 19.35%.
- Filter-selection claims would require independent holdout seeds and real off-air recordings with known transcriptions and variable keying characteristics.

## Engineering recommendation

1. Keep DeepCW multi on the cleanest **unprocessed digital-audio tap** by default, with its internal three-bin narrowband STFT feature extractor. Its built-in spectral selection already rejects substantial out-of-channel noise.
2. Do not place speech-trained RNNoise/DPDFNet in front of CW by default. Separate PSK/RTTY tests found large decoding losses, but **no CW-specific RNNoise/DPDFNet measurement** is claimed here.
3. If short impulsive QRM is present, a brief impulse blanker could be conditionally helpful; **its effect on Morse marks was not measured in this experiment**, so it needs dedicated impulse-pulse and clean-CW controls.
4. Reserve targeted notches for confidently identified unrelated carriers away from **both** desired CW tones. The earlier two-operator filter screen demonstrated a severe penalty for notching the wanted 700 Hz station.
5. Prioritize stabilizing two-station tracker identity at <50 Hz offsets over making the conventional denoiser more aggressive.

## Relevant sources

- [CW two-operator frequency/filter experiment](RESULTS_TWO_STATION_FILTERS_20261122.md)
- [Digital-mode suppression tests on PSK and RTTY](https://github.com/mbiehl66/SSB-Lab/blob/experiment/digital-mode-noise-suppression-bench-20261122/experiments/digital/20261122_digital_noise_suppression_report.md)
