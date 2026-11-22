# DeepCW: back-and-forth two-station CW filter experiment (2026-11-22)

**Status:** Executed, 5 independent Gaussian-noise seeds per non-jammer condition, using the actual bundled DeepCW CNN/CTC multi-channel implementation from the repository. Production code unchanged. Workflow: https://github.com/mbiehl66/SSB-Lab/actions/runs/45036062731 (per-case JSONL + grouped JSON are preserved as a workflow artifact).

## Setup

- Known-truth exchanges, alternating A/B/A/B with one-second breaks, no intentional overlap. Station A is 700 Hz, station B is 700+Δ Hz. 23 WPM with 5 ms keying ramps; fixed transcript for each operator: A = `CQ DE K1ABC / R R 599 K`; B = `K1ABC DE K2XYZ / RR 73`.
- Receiver-like Gaussian noise band-limited to 180–1800 Hz. Two measured whole-clip RMS SNR conditions: −8 and 0 dB. Five matched seeds (11, 23, 43, 57, 71). Each filtering option sees the *identical* generated waveform within each offset/SNR/seed cell.
- Native DeepCW multi-decoder at 48 kHz, original carrier tracker (50-Hz minimum selected separation, 15-Hz track matching, 5-s hold). Frequency-search range held at 570–1150 Hz to isolate filter effects.
- Filters (causal SciPy proxies, not the AudioWorklet code): **raw** (no extra audio filter), **broad** (4th-order Butterworth, 450–1250 Hz), **pair ±30 Hz** (4th-order Butterworth from 670 Hz to station B+30 Hz), **pair ±60 Hz** (4th-order Butterworth from 640 Hz to station B+60 Hz). In jammer tests, **notch1030** = IIR notch at 1030 Hz, nominal 10-Hz full width (Q=103); **notch700** = IIR notch at desired 700-Hz carrier, 10-Hz nominal full width (negative control).
- CER normalized by stripping spaces and punctuation, then calculating Levenshtein edits for each station assigned to its nearest detected carrier. Lower is better. Means are averages across the five seeds; the character-truth count is 31 per exchange. Results are synthetic only, one transcript and Morse speed; not an on-air validation or full audio UI/AudioWorklet test.

## Mean CER by filter and frequency offset (5 seeds per cell)

### −8 dB SNR

| Offset (Hz) | Raw CER | Broad 450–1250 | Pair ±30 Hz | Pair ±60 Hz |
|---:|---:|---:|---:|---:|
| 25 | 39.35% | 39.35% | 37.42% | 38.71% |
| 35 | 47.10% | 45.16% | 45.16% | 45.16% |
| 40 | 43.23% | 44.52% | 43.23% | 43.87% |
| 45 | 45.81% | 46.45% | 52.90% | 49.68% |
| 50 | 42.58% | 45.16% | 50.32% | 42.58% |
| 60 | 16.13% | 16.13% | 3.23% | 14.84% |
| 75 | 16.13% | 16.13% | 0.00% | 16.13% |
| 100 | 16.13% | 16.13% | 16.13% | 16.13% |

### 0 dB SNR

| Offset (Hz) | Raw CER | Broad 450–1250 | Pair ±30 Hz | Pair ±60 Hz |
|---:|---:|---:|---:|---:|
| 25 | 36.13% | 36.77% | 36.77% | 36.13% |
| 35 | 45.81% | 45.81% | 45.81% | 43.87% |
| 40 | 36.13% | 36.13% | 37.42% | 36.13% |
| 45 | 56.77% | 63.87% | 73.55% | 77.42% |
| 50 | 38.06% | 40.65% | 48.39% | 43.23% |
| 60 | 16.13% | 18.06% | 5.16% | 10.97% |
| 75 | 14.19% | 14.19% | 0.00% | 0.00% |
| 100 | 16.13% | 20.00% | 0.00% | 0.00% |

## Jammer tests: continuous 1030-Hz tone, 0 dB Gaussian SNR (5 seeds)

| Offset | Raw | Broad | 1030-Hz notch | Pair ±60 Hz | Pair+1030 notch | Incorrect 700-Hz notch |
|---:|---:|---:|---:|---:|---:|---:|
| 40 | 36.13% | 36.13% | 36.13% | 36.77% | 36.13% | 54.84% |
| 100 | 16.13% | 16.13% | 16.13% | 0.00% | 0.00% | 54.84% |

The 1030-Hz notch removes the extra candidate peak/channel that the unfiltered detector sometimes opens, but does not improve measured CER in the two tested jammer separations. A 700-Hz notch strongly degrades CER because it removes a desired station.

## Comparison aggregated across tested offsets (descriptive, not inferential)

| Separation range | SNR | Raw mean CER | Pair ±30 Hz mean CER | Change (percentage points) |
|---|---:|---:|---:|---:|
| 25–50 Hz | -8 dB | 43.61% | 45.81% | 2.19 |
| 25–50 Hz | 0 dB | 42.58% | 48.39% | 5.81 |
| 60–100 Hz | -8 dB | 16.13% | 6.45% | -9.68 |
| 60–100 Hz | 0 dB | 15.48% | 1.72% | -13.76 |

## Additional diagnostics

- At +25 dB SNR (one seed), the unfiltered native decoder still had CER 38.7% at 25 Hz, 38.7% at 40 Hz, and 41.9% at 60 Hz. This indicates that errors cannot be attributed purely to Gaussian noise. Diagnostic run: https://github.com/mbiehl66/SSB-Lab/actions/runs/45036411569
- With the *same* 0-dB waveform, experimentally changing the candidate minimum separation from 50 to 15 Hz reduced unfiltered CER at 25/40/45/50 Hz from 35.5/35.5/48.4/35.5% to 16.1/16.1/16.1/16.1% respectively. This was a transient diagnostic mutation, **not** a production change, and was not consistently beneficial across filters/SNRs. Run: https://github.com/mbiehl66/SSB-Lab/actions/runs/45036485138

## Conclusions / restrictions

1. At offsets below approximately 50 Hz, stronger passband filtering does **not** reliably improve the current CW multi-decoder's decoding. Character loss and transcript continuity primarily concern carrier acquisition/tracking, not simply noise rejection.
2. With 60–100 Hz offsets, the narrower 30-Hz-margin two-station passband frequently improves CER, especially at 0 dB SNR; the 100-Hz offset and −8 dB condition is an exception with no improvement. Thus no universal production default is established.
3. Do not enable automatic notches that can target the desired stations. A targeted notch on a known unrelated interferer can reduce spurious carrier detection, but did not improve CER in this benchmark.
4. Prioritize independent frequency-lane identity/persistence and test a narrower candidate-separation rule, then validate on variable-speed, imperfect-timing and real recorded CW QSOs. Do not change current production defaults on the strength of this synthetic test alone.

## Reproduction

- Source benchmark: [`experiments/cw/two_station_filters.py`](../../experiments/cw/two_station_filters.py).
- Workflow: [Two-station DeepCW filter benchmark](https://github.com/mbiehl66/SSB-Lab/actions/runs/45036062731).
- Logs, raw per-case JSONL and summary JSON were uploaded as artifact `deepcw-two-station-filters`.
- Only branch `experiment/cw-two-station-filter-benchmark-20261122` was changed; the `main` branch and production decoder were not modified.
