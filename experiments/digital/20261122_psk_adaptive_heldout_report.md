# Adaptive PSK31/63 receiver: held-out noise/QSB/interference evaluation

**Date:** 2026-11-22 UTC. **Status:** exploratory, not production-ready. All four GitHub Actions jobs completed successfully: [run 44970039124](https://github.com/mbiehl66/SSB-Lab/actions/runs/44970039124).

This experiment selects a BPSK FIR or QPSK blind carrier-acquisition receiver **from received audio only**, then locks the choice for the entire transmission. It does **not** use the known transmitted message, true injected SNR, reference CER or noise-type label for selection. Automatic verified carrier-gap detection and within-message switching are **not implemented**; callers must confirm the end of a transmission to start a fresh burst.

## Data and outcomes

Each mode used two held-out reference messages and two independent seeded backgrounds (one seed per message), 28 known-text conditions per replication, plus two no-reference controls per replication. That is **56 known-message comparisons + 4 background-only controls per mode**, each evaluated with nominal/fixed-enhanced/adaptive receivers: 180 rows per mode, **720 rows** overall. The 200–3,500 Hz audio-band SNR is a controlled injected quantity, *not* the estimator's quality proxy. The recorded RTTY interference was from the [W6IWI March recording](https://w6iwi.org/rtty/audio/websdr_recording_2022-03-15T05_45_16Z_7086.0kHz.wav) at **180–215 s**, deliberately separated from the 600–630 s development window (SHA-256 \`2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6\`).

**Mean CER** below is the unweighted average over 56 test conditions, including many severe conditions where CER is approximately 100%. It is **not** an error rate representing the frequency of real-world HF conditions, and neither condition count nor two seeds supports a significance claim.

| Mode | Nominal mean CER | Fixed enhanced mean CER | Adaptive mean CER | Adaptive improved/worse/tied against nominal | Candidate selected / 60 scenes |
|---|---:|---:|---:|---|---:|
| BPSK31 | 35.06% | 28.57% | **28.96%** | 13 / 2 / 41 | 28 |
| BPSK63 | 46.00% | 45.82% | **45.28%** | 12 / 4 / 40 | 30 |
| QPSK31 | 46.06% | 38.92% | **38.92%** | 4 / 0 / 52 | 20 |
| QPSK63 | 50.71% | 44.82% | **49.02%** | 4 / 0 / 52 | 18 |

The fixed BPSK enhancement is Kaiser FIR with cutoff 0.55×baud. The fixed QPSK enhancement is the 112-symbol fourth-power/Viterbi blind carrier estimator (no unsafe phase AFC). The adaptive receiver made **zero false character emissions across the four six-second AWGN-only and recorded-HF-only negative controls per mode** (the controls contain no synthetic wanted PSK; one recorded on-air interference source may contain other modes).

## Concrete replicated examples

The following numbers are CER averaged across both held-out messages/seeds in each condition:

| Mode and test | Nominal | Fixed enhanced | Adaptive | Interpretation |
|---|---:|---:|---:|---|
| BPSK31, 30 Hz adjacent +6 dB, no QSB | 60.0% | 10.0% | 10.0% | Selection appropriately enabled selective FIR |
| BPSK31, 50 Hz adjacent +6 dB, 12 dB QSB | 74.5% | 0.0% | 0.0% | Major improvement in this two-replication case |
| BPSK31, −10 dB Gaussian, no QSB | 1.02% | 2.04% | 2.04% | **Small but real regression** from filtering |
| BPSK63, 30 Hz adjacent +6 dB, no QSB | 100.0% | 100.0% | 100.0% | Neither filter can resolve this stronger overlapping station |
| BPSK63, −10 dB Gaussian, no QSB | 24.95% | 26.04% | 26.04% | Mixed, seed-dependent regression |
| QPSK31, ±5 Hz offset, AWGN 0 dB, no QSB | 100.0% | 0.0% | 0.0% | Adaptive blind acquisition works under this condition |
| QPSK31, −5 Hz offset, AWGN 0 dB, 12 dB QSB | 100.0% | 100.0% | 100.0% | Acquisition remains unresolved under fading |
| QPSK63, −5 Hz offset, AWGN 0 dB, 12 dB QSB | 82.65% | 15.13% | 82.65% | **Adaptive policy failed to enable a potentially useful estimator** |
| QPSK63, 30 Hz adjacent +6 dB, no QSB | 100.0% | 100.0% | 100.0% | Strong same-mode QRM remains a failure case |

## Why the first policy cannot be promoted

1. **Envelope-derived QSB severely underestimates some actual deep fades**, particularly when the background dominates wanted amplitude. Example: injected 12–24 dB attenuation frequently produces feature values only about 2–6 dB. Therefore the guard \`qsb_envelope_spread_db>=12\` is not a dependable deep-fading classifier.
2. **Noise and fading cannot be represented by a scalar uncalibrated quality proxy.** Its thresholds of 8/12 dB for BPSK and 11/8 dB for QPSK are feature-unit rules, *not* RF SNR levels and not equivalent to the known injected SNRs.
3. **BPSK31/63 do sometimes get worse.** Filtered BPSK31 had two regressions on held-out Gaussian noise. BPSK63 had four regressions. Average benefit is not a blanket safety guarantee.
4. **QPSK63's conservative gate rejects useful blind acquisition under some fading.** Fixed blind reduced QPSK63 CER substantially on shifted/faded signals where the adaptive policy stayed nominal.
5. **Some interference is simply too close or too strong for either available receiver.** +30 Hz, +6 dB adjacent signal produced 100% CER for BPSK63 and QPSK63 in this test.
6. **Operational limitations:** 3.65-second initial buffer; no independent verified PSK transmitter in this experiment; deterministic sinusoidal common-amplitude QSB rather than realistic multipath or mark/space-selective fading; only two reference messages and two noise seeds; no CPU/latency benchmark on the user's Mac; no validated gap detector for burst-level switching. This is not ready to be enabled in the application.

## Production-development recommendation

- Keep original receiver as fallback, and do **not** merge this initial adaptive threshold policy into the production path.
- Retain optional Kaiser for BPSK31 when a credible adjacent-interferer detector is independently validated; BPSK63's case is weaker.
- Continue using code-aware QPSK blind acquisition only with its existing confidence gates, but improve carrier acquisition for ±5Hz offsets under QSB.
- Develop a noise-aware fading metric from symbol-envelope or per-frame channel-power estimates with an explicit uncertainty/observability gate, rather than the present global raw audio envelope.
- Refit thresholds on a designated new *development* sample; only then test on further unseen messages, multiple independent seeds, actual fading/QRM recordings, and a verified independent transmitted-text source. Do not tune on this held-out set and then call it held out.

## Permanent evidence

- [BPSK31 trial rows](20261122_adaptive_bpsk31_heldout.json)
- [BPSK63 trial rows](20261122_adaptive_bpsk63_heldout.json)
- [QPSK31 trial rows](20261122_adaptive_qpsk31_heldout.json)
- [QPSK63 trial rows](20261122_adaptive_qpsk63_heldout.json)
- [Adaptive decision policy](../../app/SSB_Speech_Lab_v4_2_0/tests/experimental_adaptive_psk.py)
- [Held-out benchmark driver](../../app/SSB_Speech_Lab_v4_2_0/tests/benchmark_psk_adaptive_heldout.py)
- [Tests](../../app/SSB_Speech_Lab_v4_2_0/tests/test_adaptive_psk.py)
- [CI workflow](../../.github/workflows/adaptive-psk-heldout.yml)
