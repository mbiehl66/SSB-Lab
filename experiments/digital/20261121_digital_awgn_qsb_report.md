# Controlled PSK/RTTY noise, fading and adjacent-interference stress test — 2026-11-21

**Status:** All five GitHub Actions jobs succeeded; 372 archived trial rows. [Measured CI run](https://github.com/mbiehl66/SSB-Lab/actions/runs/44967609324) · [Full trial JSON](20261121_digital_awgn_qsb_full_results.json) · [Implementation](../../app/SSB_Speech_Lab_v4_2_0/tests/benchmark_digital_awgn_qsb_20261121.py).

## Experimental design

- **Receiver:** actual staged pydigi-derived StreamingPSK or StreamingRTTY, experimental QPSK blind carrier selection as second QPSK receiver, and Kaiser 0.55-baud FIR as second BPSK receiver.
- **Source text:** PSK `CQ CQ TEST DE VA3MQS 599 73 K RY TEST 12345` (43 chars), RTTY `CQ CQ TEST DE VA3MQS 599 73 RYRY TEST` (37 chars). Modulator and decoder are in the same application: **not independent interoperability validation**.
- **SNR:** pre-fading wanted-to-background average-power ratio *within 200–3,500 Hz audio*, NOT Eb/N0 or calibrated RF SNR; effective post-fading ratio is recorded in each row. AWGN −15, −10, −5, 0, +5, +10 dB; sinusoidal common-gain QSB depths 0, 12 (0.18 Hz), 24 (0.33 Hz) dB; fixed phase and fixed PRNG seed.
- **Recorded backgrounds:** [Freesound HF static](https://freesound.org/people/CZghost/sounds/840209/) (CC BY 4.0, credit CZghost; publicly accessible lossy OGG SHA-256 `c7b40c2a1d96a40535f15a4ee4a3e8cac9159e2cff7b67910efa53805bbd16b4`) and [W6IWI March 2022 off-air RTTY](https://w6iwi.org/rtty/audio/websdr_recording_2022-03-15T05_45_16Z_7086.0kHz.wav) (SHA-256 `2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6`; **contains actual on-air transmissions, hence RF interference, not noise-only**).
- **Metric:** full-stream Levenshtein edit distance divided by reference character count. No-reference controls report emitted character counts instead. No selection or adjustment based on test-text content.

## Representative measured character-error rates

All values below are percentages from a single known-text trial under the indicated scenario. "Filter" is the experimental Kaiser 0.55-baud FIR; "Blind" is the experimental fourth-power-plus-Viterbi acquisition. Dash means that the RTTY model did not include that scenario.

### BPSK31

| Scenario | Nominal CER | Kaiser 0.55 CER |
|---|---:|---:|
| Clean | 0.0% | 0.0% |
| AWGN −10 dB; no QSB | 4.7% | 2.3% |
| AWGN 0 dB; 12 dB QSB | 0.0% | 2.3% |
| AWGN 0 dB; 24 dB QSB | 51.2% | 60.5% |
| HF static −10 dB; no QSB | 7.0% | 7.0% |
| HF static 0 dB; 12 dB QSB | 7.0% | 7.0% |
| Recorded RTTY interference −10 dB; 12 dB QSB | 0.0% | 0.0% |
| Adjacent 30 Hz, +6 dB; no QSB | 25.6% | 4.7% |
| +5 Hz offset, AWGN 0 dB, 12 dB QSB | 30.2% | 32.6% |

Across 39 paired known-text scenarios, the experimental alternative improved 11, worsened 6, and tied 22; these are **condition counts**, not independent message replications or statistical significance tests.

### BPSK63

| Scenario | Nominal CER | Kaiser 0.55 CER |
|---|---:|---:|
| Clean | 0.0% | 0.0% |
| AWGN −10 dB; no QSB | 25.6% | 16.3% |
| AWGN 0 dB; 12 dB QSB | 2.3% | 0.0% |
| AWGN 0 dB; 24 dB QSB | 60.5% | 62.8% |
| HF static −10 dB; no QSB | 48.8% | 32.6% |
| HF static 0 dB; 12 dB QSB | 14.0% | 7.0% |
| Recorded RTTY interference −10 dB; 12 dB QSB | 34.9% | 14.0% |
| Adjacent 30 Hz, +6 dB; no QSB | 100.0% | 100.0% |
| +5 Hz offset, AWGN 0 dB, 12 dB QSB | 23.3% | 20.9% |

Across 39 paired known-text scenarios, the experimental alternative improved 13, worsened 4, and tied 22; these are **condition counts**, not independent message replications or statistical significance tests.

### QPSK31

| Scenario | Nominal CER | Blind-acquisition CER |
|---|---:|---:|
| Clean | 0.0% | 0.0% |
| AWGN −10 dB; no QSB | 0.0% | 0.0% |
| AWGN 0 dB; 12 dB QSB | 0.0% | 0.0% |
| AWGN 0 dB; 24 dB QSB | 37.2% | 37.2% |
| HF static −10 dB; no QSB | 0.0% | 0.0% |
| HF static 0 dB; 12 dB QSB | 0.0% | 0.0% |
| Recorded RTTY interference −10 dB; 12 dB QSB | 0.0% | 0.0% |
| Adjacent 30 Hz, +6 dB; no QSB | 60.5% | 60.5% |
| +5 Hz offset, AWGN 0 dB, 12 dB QSB | 100.0% | 100.0% |

Across 39 paired known-text scenarios, the experimental alternative improved 0, worsened 0, and tied 39; these are **condition counts**, not independent message replications or statistical significance tests.

### QPSK63

| Scenario | Nominal CER | Blind-acquisition CER |
|---|---:|---:|
| Clean | 0.0% | 0.0% |
| AWGN −10 dB; no QSB | 9.3% | 9.3% |
| AWGN 0 dB; 12 dB QSB | 9.3% | 9.3% |
| AWGN 0 dB; 24 dB QSB | 51.2% | 51.2% |
| HF static −10 dB; no QSB | 90.7% | 90.7% |
| HF static 0 dB; 12 dB QSB | 37.2% | 37.2% |
| Recorded RTTY interference −10 dB; 12 dB QSB | 30.2% | 30.2% |
| Adjacent 30 Hz, +6 dB; no QSB | 100.0% | 100.0% |
| +5 Hz offset, AWGN 0 dB, 12 dB QSB | 100.0% | 100.0% |

Across 39 paired known-text scenarios, the experimental alternative improved 1, worsened 0, and tied 38; these are **condition counts**, not independent message replications or statistical significance tests.

### RTTY

| Scenario | Nominal CER | Alternative |
|---|---:|---:|
| Clean | 0.0% | — |
| AWGN −10 dB; no QSB | 70.3% | — |
| AWGN 0 dB; 12 dB QSB | 32.4% | — |
| AWGN 0 dB; 24 dB QSB | 67.6% | — |
| HF static −10 dB; no QSB | 91.9% | — |
| HF static 0 dB; 12 dB QSB | 48.6% | — |
| Recorded RTTY interference −10 dB; 12 dB QSB | 64.9% | — |

## Noise-only false character controls

| Mode | Receiver | 6s Gaussian only | 6s HF static only |
|---|---|---:|---:|
| BPSK31 | nominal | 0 | 0 |
| BPSK31 | kaiser055 | 0 | 0 |
| BPSK63 | nominal | 0 | 0 |
| BPSK63 | kaiser055 | 0 | 0 |
| QPSK31 | nominal | 0 | 0 |
| QPSK31 | blind | 0 | 0 |
| QPSK63 | nominal | 0 | 0 |
| QPSK63 | blind | 0 | 0 |
| RTTY | nominal | 11 | 9 |

**Qualitative reading:** Both QPSK modes decoded a clean unshifted message exactly. Neither the original nor blind QPSK receiver acquired a +5 Hz shifted signal under 0 dB audio-band AWGN and 12 dB QSB: each had 100% CER and blind acquisition declined (recorded `acquisition=false`). This does **not** negate clean-offset performance established on independent MultiPSK waveforms; it identifies a real unresolved weak/faded acquisition case. The Kaiser filter helps BPSK31 against a strong +30 Hz station but is **not uniformly better**: severe QSB and some offsets became worse. RTTY had high CER under QSB and emitted 11 false characters with Gaussian-only audio and 9 with recorded static-only audio (each 6 seconds). No production defaults should be changed on these pilot measurements alone.

**Limitations:** One short reference message and one fixed noise realization per mode; no stochastic multipath/frequency-selective fading, genuine Rayleigh/Rician channel, drift, receiver AGC dynamics, TX spectral imperfection model, or multi-seed uncertainty interval. Strong-adjacent test uses a project-generated interferer. Noise spectra differ substantially, so raw audio-band SNR is not an equivalent demodulator noise metric. Formal held-out validation and independent transmitter/receiver comparison remain necessary.
