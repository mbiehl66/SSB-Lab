# Experimental adaptive PSK31/63 receiver — design and safety contract

**Scope:** BPSK31/63 and QPSK31/63 only. **Status:** experimental / draft PR; do not enable by default. The code is at \`tests/experimental_adaptive_psk.py\`. It is **not connected** to \`digital._psk_receiver()\` or to the app UI.

## Why the decision is burst-locked

The modem is differential PSK with Varicode state and, for QPSK, a Viterbi trellis. Applying a new FIR mid-stream changes group delay and symbol phase; recreating a receiver can lose/duplicate characters. The experimental receiver therefore buffers 3.65 seconds, calculates receive-audio features, selects a complete receiver implementation, replays the buffered audio and then streams continuously without changing state. A verified end-of-transmission is required for \`begin_new_burst()\`. Brief carrier fades **must not** be interpreted as a transmission boundary. The current module does not infer verified DCD gaps.

This imposes an initial **3.65s display latency** (plus computational processing) which is a limitation; the BPSK and QPSK63 variants could use a smaller buffer, to be measured before deployment.

## Observed-input features (not ground truth)

- \`carrier_snr_proxy_db\`: narrowband PSD excess around the user-selected audio tone relative to a median spectral floor estimated outside it. **Not calibrated SNR;** cannot substitute for known injected audio-band SNR, RF SNR, Eb/N0 or noise floor estimation in colored/interfered signals.
- \`qsb_envelope_spread_db\`: 10th-to-90th percentile amplitude variation of a narrow band around the wanted tone, from 250-ms windows. Includes changes from modulation, AGC and interference. **Not** a pure fading-depth or time-varying-channel estimator.
- \`nearby_interferer_evidence\`: asymmetric spectral power in frequency-dependent outer guard bands. May miss an overlapping interferer or be confused by modulation/other signals. Not a validated noise-type classifier.

The classifier receives no known transmitted text, injected noise level, CER, seed, or oracle frequency. No unsafe pydigi phase AFC.

## Initial policy — deliberately provisional

| Mode | Allow experimental setting when | Force nominal when |
|---|---|---|
| BPSK31/63 | \`nearby_interferer_evidence\` and QSB envelope spread <9 dB, OR proxy <=8 dB and spread <8 dB | Envelope spread >=12 dB, or otherwise insufficient reason for selective FIR |
| QPSK31/63 | proxy >=11 dB; spread <12 dB; no nearby-interference evidence | Weak/ambiguous carrier, nearby interference evidence, or deep QSB |
| Hysteresis | Across separately confirmed bursts only: BPSK keep FIR down to proxy 12 dB with low QSB, QPSK keep blind down to proxy 8 dB | No mid-burst switching |

**These proxy thresholds have not been calibrated to an actual SNR scale and are hypotheses, not recommendations.** They are fixed in code prior to held-out tests; optimize only on a separately designated development subset and rerun fresh held-out tests when changing them.

## Comparison protocol

[Workflow](../../../.github/workflows/adaptive-psk-heldout.yml) runs unit/regression safety tests and a two-seed, two-message heldout benchmark per mode; uses W6IWI 2022 on-air RTTY received audio at a different segment (180–215 seconds vs 600–630 seconds in pilot). The decoded text from three strategies — always nominal, always enhanced, and adaptive — is compared to the *known generated message* by full-stream Levenshtein CER, plus false characters on backgrounds without a generated target. All receiver alternatives see the same waveform. A separate independent-transmitter validation remains necessary.

Do not infer a lower mean CER establishes clinical/statistical significance with only two seeds, or that a clean known-text result demonstrates independent interoperability.

## Deployment gates

1. Multi-seed heldout CER improves *or at least does not worsen* versus nominal in each mode and important fading/adjacent strata; report counts and uncertainty, not only averages.
2. No new noise-only false characters; no mid-word duplication/loss; preserve chunk-size invariance and AFP/AFC safety.
3. Calibrate feature thresholds against actual wanted-signal status on long off-air transmissions, especially with signals offset a few Hz.
4. Create a verified burst-boundary detector or verified external DCD contract before enabling automatic per-burst changes in the app. Avoid hard reset on simple fade.
5. Evaluate CPU and 3.65s acquisition latency on the actual Mac audio path; user must have explicit off/auto controls.

**All experimental results and measured failures are retained in GitHub and not merged into main.**
