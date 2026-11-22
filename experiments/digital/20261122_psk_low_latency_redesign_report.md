# PSK31/63: low-latency receiver redesign, measured outcome

**Status:** staged in draft PRs #20 and #21, **not merged into production**. Tested 2026-11-22 UTC.

## Decision: fixed FIR, not adaptive switching, for BPSK31/63

The prior 56-condition held-out experiment provided no meaningful average benefit for adaptive FIR switching relative to always-on Kaiser 0.55-baud FIR: BPSK31 fixed **28.57%** mean CER vs adaptive **28.96%**, BPSK63 fixed **45.82%** vs adaptive **45.28%**. Severe noise/fading sometimes favored nominal, but proxy thresholds were unreliable and introduced a 3.65-second classifier buffer.

The fixed Kaiser FIR has **65 taps at the post-decimation complex sample rate** and is applied incrementally using existing decoder sample/FIR state. Group delay: **64 ms** (31.25 baud, 500 Hz rate) and **32 ms** (62.5 baud, 1,000 Hz rate). This filter is not an audio-buffer process and does not need SNR estimation, spectral classification or state-disrupting switching. Staged app receiver factory defaults to the fixed BPSK FIR, with explicit \`filter_profile='baseline'\` override. Normal QPSK factory defaults remain unchanged.

[Regression CI, passed](https://github.com/mbiehl66/SSB-Lab/actions/runs/44971986936) · [Fixed FIR PR](https://github.com/mbiehl66/SSB-Lab/pull/20).

**Do not confuse FIR group delay with total modem text latency.** Filter states survive arbitrary audio chunking; no multi-second lookahead is introduced.

## Redesign: continuous QPSK31/63 carrier acquisition

The 112-symbol buffered QPSK blind-acquisition algorithm waits **3.584 seconds at QPSK31** or **1.792 seconds at QPSK63** before even beginning the chosen receiver's output replay.

The new **StreamingQPSKTracker** starts decoding the *first* input audio sample with an ordinary stateful QPSK/Viterbi receiver, and in parallel scores possible frequency offsets using a small **symbol-rate**, 16-state convolutional trellis. Frequency retuning changes only the NCO frequency; the NCO phase, FIR state, symbol timing, 32-symbol Viterbi state and Varicode state all persist. No audio is withheld or replayed.

- First frequency decision after 24 QPSK symbols: **0.768 s QPSK31**, **0.384 s QPSK63**.
- Initial search ±10 Hz (1 Hz grid). Later local tracking searches ±1.5 Hz; confidence gated by code-path cost, benefit against unchanged tuning, phase coherence and transition activity. Fine tracking requires agreement across two consecutive windows.
- Late large ±8–10 Hz changes require repeated confirmation to reduce alias-runaway on faded audio. This safety change eliminates the observed late incorrect extreme retunes in the tested AWGN/QSB samples. Late correct retunes can nevertheless arrive after most characters have passed.
- **No unsafe pydigi PhaseAFC integrator**. No known preamble or transmitted text supplied to the decision algorithm.
- QPSK tracking is **opt-in** through \`digital._psk_receiver(..., qpsk_streaming_tracking=True)\` and is *not* on by default in the app. Do not enable by default until independent on-air validation.

### Repeated benchmark: final guarded tracker, 34 known-text cases per mode

Two held-out messages, different PRNG noise seeds, clean offsets ±5/±8 Hz, filtered AWGN, 12-dB deterministic sinusoidal QSB, +6dB station at +30 Hz and real off-air W6IWI RTTY HF interference. Each case evaluated by nominal QPSK, previous 112-symbol blind acquisition and 24-symbol streaming tracker. CER is full-string Levenshtein distance divided by known reference text length.

**These are unweighted condition means, not expected natural-world HF error rates.** Same-project synthetic transmitter/receiver and only two noise seeds: not an independent compatibility or statistical-significance claim.

| Mode | Nominal mean CER | Buffered 112-symbol mean CER | Streaming 24-symbol mean CER | Streaming median real-time factor | Buffered median real-time factor |
|---|---:|---:|---:|---:|---:|
| QPSK31 | 75.14% | **19.26%** | 23.45% | **0.109** | 0.194 |
| QPSK63 | 59.19% | **34.87%** | 36.63% | **0.093** | 0.128 |

"Real-time factor" = CPU wall time / audio duration on an Ubuntu GitHub-hosted runner; the live Mac audio callback needs its own latency/overrun measurement. All four noise-only/recorded-HF-only negative controls per mode produced **zero false decoded characters and no false carrier retunes** with the final streaming tracker.

**Clean known text at carrier ±5 and ±8 Hz decoded at 0% CER for both QPSK31/63** under the final tracker. At 0 dB audio AWGN without QSB, shifted carrier +5 Hz likewise decoded both messages correctly. At −10 dB AWGN shifted signals generally fail acquisition on both the long-buffered and streaming variants; at 0 dB with 12-dB QSB, some trials still fail or acquire only after message loss. Strong adjacent QRM is also unresolved. The streaming tracker is **not** uniformly as accurate as the older long-buffered version, but avoids its multi-second input buffer and uses considerably less CPU time.

### Clarifying first-character latency

A no-buffer receiver does **not** imply every test transmission produces a character in under one second. The project's **own synthetic QPSK transmitter sends 64 zero preamble symbols** (2.048 s at QPSK31; 1.024 s at QPSK63), followed by message data. The 32-symbol Viterbi traceback contributes approximately **1.024 s** (31 baud) or **0.512 s** (63 baud) before output bits can be emitted.

On these particular clean project-generated clips, first character was observed after **3.413s QPSK31** or **1.707s QPSK63** with the streaming tracker, versus **3.584s / 1.792s** using the buffered112 design. The 3.4s QPSK31 figure is dominated by TX preamble + FEC traceback, **not by a receiver-side 3.4s buffer**. Shortening the TX preamble or Viterbi traceback could reduce time to first character, but must be validated independently for reliability/interoperability.

## Verification, deployment gates and files

- [QPSK no-buffer safety tests; final revision passed](https://github.com/mbiehl66/SSB-Lab/actions/runs/44972639996) (no extra audio storage, clean ±5, chunk invariance, noise false-correction control, app-factory flag, no phase AFC)
- [QPSK final guarded benchmark; both jobs passed](https://github.com/mbiehl66/SSB-Lab/actions/runs/44972639995)
- [QPSK31 final 114 measured rows](20261122_fast_qpsk31_guarded_benchmark.json)
- [QPSK63 final 114 measured rows](20261122_fast_qpsk63_guarded_benchmark.json)
- [Initial ungated QPSK31 benchmark](20261122_fast_qpsk31_benchmark.json); [QPSK63 initial](20261122_fast_qpsk63_benchmark.json), retained to document why safety gating changed
- [Streaming tracker implementation](../../app/SSB_Speech_Lab_v4_2_0/pydigi_vendor/qpsk_tracking.py) · [QPSK tracker draft PR](https://github.com/mbiehl66/SSB-Lab/pull/21)
- [BPSK fixed FIR implementation](../../app/SSB_Speech_Lab_v4_2_0/pydigi_vendor/streaming.py)
- [QPSK fast benchmark driver](../../app/SSB_Speech_Lab_v4_2_0/tests/benchmark_qpsk_fast_tracker.py)

**Remaining before default activation:** test Mac audio callbacks for overruns; independent known-text fldigi/MultiPSK TX; longer messages/receiver timing drift; QSB with multiple seeds, stochastic multipath and real recordings; variable-frequency drift; prolonged noise-only false retunes; stronger adjacent station conditions. Final current finding is ready for an **explicit optional QPSK trial**, not automatic default production. No merges to main.
