# PSK receive-filter audit — 21 November 2026

**Status: experimental; no deployed decoder code, transmit path, or default filter changed.**

## Scope and implementation

The staged pydigi-derived PSK receiver on `feature/digital-bidirectional-psk-rtty-20261121` is used unchanged except for test-only replacement of its first/second FIR coefficient arrays and fresh filter state. Seven initial filters: baseline two short rectangular moving averages, doubled moving average, Kaiser low-pass with cutoff 0.70 or 0.55 times baud, RRC-shaped FIR with roll-off 0.35 or 0.65, and stronger pre-decimation anti-alias filtering combined with Kaiser 0.70. They are 16/32/65-tap second-stage filters, plus optional 97-tap first-stage FIR. The phase-shaped project transmitter is **not RRC shaped**, so the experimental receiver-only RRC is not mathematically exact TX-matched filtering.

Pilot tests the real `StreamingPSK` 48-kHz receiver with four modes, a fixed 21-character project-generated known-text message, a different project-generated interfering message at +30/+50/+100 and −30 Hz, fixed +6dB/equal interferer levels, ±3Hz tuning offsets, seeded −10dB wideband AWGN and recorded 20m W6IWI background at −10dB, plus noise-only controls. No AFC, DCD, symbol clock, 48k→8k adapter, transmit or licensing changes.

The later **validation** uses a different 50-character known-text message, a separate 40m W6IWI recording around 600s, ±5Hz tuning offsets, ±30/±50Hz interferers +6dB, different seeded −12dB Gaussian noise, recorded HF background at −10 and −15dB, noise-only negative controls, and independent published `dog63.wav` known-text BPSK63. It checks full decoding with large and 1237-sample chunks (identical outcomes in all 16 tests).

## Pilot adjacent-channel mean CER

| Modulation | Baseline | Kaiser 0.55 × baud | RRC 0.35 | RRC 0.65 |
|---|---:|---:|---:|---:|
| BPSK31 | 8.57% | **3.81%** | 10.48% | 19.05% |
| BPSK63 | 79.05% | 79.05% | 80.00% | 77.14% |
| QPSK31 | 40.00% | 26.67% | **16.19%** | 29.52% |
| QPSK63 | 80.00% | 80.00% | 80.00% | 80.00% |

Pilot means describe exactly 5 predetermined adjacent-signal cases per row; they are neither random trials nor population estimates. The simple doubled moving-average failed even clean decoding in all modes (CER ~90–100%), exposing severe ISI. No tested filter solves close-in PSK63.

## Held-out-message validation

| Modulation | Baseline mean adjacent CER | Kaiser 0.55 mean | RRC 0.65 mean |
|---|---:|---:|---:|
| BPSK31 | 14.0% | **3.0%** | 2.0% |
| BPSK63 | 100.0% | 100.0% | 98.5% |
| QPSK31 | 30.5% | **12.5%** | 20.5% |
| QPSK63 | 100.0% | 100.0% | 100.0% |

These means cover four particular +6dB stronger interfering-station cases at ±30 and ±50Hz. The pilot and validation reference texts differ, as do interferer messages and ambient noise. Use within-run, same-input comparisons.

## Recorded HF noise and tuning trade-offs

- BPSK31: all selected validation filters and baseline recovered the full text at −15dB recorded wideband HF noise. But at −12dB AWGN, Kaiser 0.55 increased CER from baseline **8% to 10%**; this is not universal improvement.
- BPSK63: the independent published 62-character BPSK63 recording decoded **exactly under baseline and all three candidate filters**. At −15dB recorded 40m HF background, baseline CER was 16% versus Kaiser 0.55 0%, but at −12dB AWGN baseline 72% versus Kaiser 0.55 74%. Adjacent ±30/±50Hz stronger QRM remains near 100% CER.
- QPSK31: carrier offset **±3Hz pilot and ±5Hz validation produced 100% CER in every tested configuration**, including baseline. At −12dB validation AWGN, Kaiser 0.55 improved CER 10%→6%, though the ±5Hz carrier failure remains.
- QPSK63: −12dB AWGN baseline 100% CER versus 50% Kaiser 0.70 and 52% RRC 0.65, but no adjacent-signal improvement, and Kaiser 0.70 produced 4% CER against recorded HF noise at −15dB versus baseline 0%. At ±5Hz, errors were nonzero for all filters (baseline 6% per polarity).
- Noise-only controls emitted zero characters in all tested pilot/validation filter configurations, but were short and cover few noise segments. No false-positive rate per real-world operating hour is established.

## Engineering interpretation

1. **BPSK31:** Kaiser low-pass cutoff 0.55 × baud is the best broadly promising selective candidate among those tested: improvement persists in two messages and two separate interference configurations, although AWGN degradation in validation precludes claiming universal benefit. It is justified for further research, not deployment.
2. **QPSK31:** the same 0.55 Kaiser filter improves adjacent decoding in both test groups, but the uncorrected ±3/5Hz carrier-offset failure is a major release blocker. Fix stable carrier recovery before assuming a narrow mode filter will work during drifting QSOs. Do not simply enable upstream AFC with its documented runaway issue.
3. **Both 63-baud modes:** close-in (+30/−30/±50Hz) stronger co-channel-like interference remains extremely damaging. Frequency selectivity alone cannot solve severe overlapping-channel interference without rejecting part of the desired PSK63 signal.
4. **Filtering architecture:** 4-symbol-spanning FIR and receiver-side RRC windows can be useful, but one cannot call them an optimal matched filter absent verified transmitter pulse shape and group-delay/timing studies. Anti-alias replacement by itself showed no compelling QRM benefit here.

## What this does NOT establish

- No recorded on-air PSK QSO with independent transmitted text and independently measured CER was assessed. Most positive-message signals use the **same project's PSK transmitter**, though the BPSK63 dog63 recording is independent.
- No fldigi head-to-head, field survey, fade/oscillator tolerance distribution or statistical interval was computed. Wideband noise SNR is 200–3500Hz audio power ratio, not Eb/N0.
- Test filter arrays are reconfigured only on fresh experimental receivers. No production source or main branch changed; no RF PTT was keyed.
- GPLv3-or-later obligations from vendored pydigi remain unchanged.

## Sources and durable results

- [Full pilot CI (passed)](https://github.com/mbiehl66/SSB-Lab/actions/runs/44926743970); permanent JSON on pilot branch: `experiments/digital/psk_20261121_filter_pilot.json`.
- [Held-out validation CI (passed)](https://github.com/mbiehl66/SSB-Lab/actions/runs/44927107651); permanent JSON here: `experiments/digital/psk_20261121_filter_validation.json`.
- `app/SSB_Speech_Lab_v4_2_0/tests/benchmark_psk_filter_pilot.py` and `tests/benchmark_psk_filter_validation.py`.
- Source real HF WAVs: https://w6iwi.org/rtty/audio/ ; independent BPSK63: https://swharden.com/static/2022/10/16/dog63.wav
- Base project branch and [QPSK survivor-path DCD audit](https://github.com/mbiehl66/SSB-Lab/blob/feature/digital-bidirectional-psk-rtty-20261121/app/SSB_Speech_Lab_v4_2_0/pydigi_vendor/QPSK_DCD_20261121.md).
