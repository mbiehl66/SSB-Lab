# PSK31/PSK63 real-noise and adjacent-channel stress audit — 2026-11-21

**Development feature only:** This audit tests the `pydigi_vendor.streaming.StreamingPSK` receiver staged on PR #7. It does not claim a production release, an independent fldigi comparison, or statistically representative error rates.

## Recordings and method

- User-uploaded [WebSDR recording, 14.086 MHz](https://github.com/mbiehl66/SSB-Lab/pull/7) (`websdr_recording_2022-06-14T23_08_37Z_14086.0kHz.wav`, 120–143 s) and user-uploaded `Solar noise 1a.mp4` (5–28 s). This local experiment's 40-character synthetic PSK text was sent through the staged receiver; an independently generated 62-character BPSK63 `dog63.wav` provided an out-of-family reference.
- Two **public high-quality OGG previews** (not authenticated original WAVs) of Freesound [multiple PSK31 signals](https://freesound.org/people/kb7clx/sounds/242994/) by kb7clx (CC0) and [15-minute HF static](https://freesound.org/people/CZghost/sounds/840209/) by CZghost (CC BY 4.0). The actual checked-in PSK encoder/receiver was run through [GitHub Actions 44913541942](https://github.com/mbiehl66/SSB-Lab/actions/runs/44913541942), with [results artifact](https://github.com/mbiehl66/SSB-Lab/actions/runs/44913541942/artifacts).
- **SNR:** desired versus interferer/noise power across 200–3500 Hz audio bandwidth, not Eb/N0. All decoders tuned at 1000 Hz, AFC off; no additional SSB speech noise-suppression chain. The local uploaded-noise trial suite comprised 5 clean references, 80 mixed-noise combinations (8 SNRs × 2 backgrounds × 5 reference/mode variants) and 8 noise-only controls. The Freesound static benchmark comprised 48 mixes (2 time windows × 4 modes × 6 SNRs). Each condition uses one fixed message and fixed excerpt; error rates must **not** be interpreted as population means.

## Error rate at −10 dB audio SNR

| Signal | Uploaded WebSDR | Uploaded solar | Freesound HF static window 0s | Freesound HF static window 300s |
|:--|--:|--:|--:|--:|
| BPSK31, project-generated 40 chars | 0% | 2.5% | 7.5% | 5% |
| BPSK63, project-generated 40 chars | 5% | 27.5% | 50% | 27.5% |
| QPSK31, project-generated 40 chars | 0% | 100% | 100% | 100% |
| QPSK63, project-generated 40 chars | 100% | 100% | 100% | 100% |
| Independent BPSK63 `dog63.wav`, 62 chars | 11.29% | 25.81% | Not tested | Not tested |

The **independent dog63 clean reference** recovered 62/62 characters. With the two Freesound static excerpts, all four modes recovered 40/40 at 0 dB and +5 dB. QPSK63 often produces zero output under weaker signals when its phase-coherence DCD closes.

## Crowded 20 m PSK31 preview

From six carrier candidates, the checked-in SSB Lab BPSK31 receiver recovered at **1879.4 Hz**:

> CQ CQ de AM07HY AM07HY from DIE S-233 (Spanish Award Islands) pse k

This is qualitative copy from a lossy preview. The clip has **no independent sent-text reference**; do not calculate CER from the number of output characters. 18 tone/mode/polarity combinations were tried in total.

## Adjacent PSK interferer

Two independent-text synthesized PSK messages, same speed/mode, desired carrier at 1000 Hz and interferer at ±30/±50/±100 Hz. Interferer level = equal desired power or +6 dB stronger; **48 comparisons**. CER for the station **+30 Hz above** the desired tone:

| Mode | Equal power | Interferer +6 dB |
|--|--:|--:|
| BPSK31 | 0% | 50% |
| BPSK63 | 85% | 100% |
| QPSK31 | 0% | 97.5% |
| QPSK63 | 100% | 100% |

At **+100 Hz and equal power**, all four modes recovered the reference exactly, but QPSK63 had **85% CER** with an interferer +6 dB stronger. These are deterministic waveform collisions, not multiple statistical replications.

## Carrier-detection ablation

Only the QPSK receiver's `squelch_enabled` flag was changed; DSP filters, Varicode and Viterbi were unchanged.

- QPSK31 at −10 dB uploaded solar: **100% CER with DCD**, **0% without DCD**.
- QPSK63 at −10 dB uploaded WebSDR: **100%** versus **15%**.
- QPSK63 at −7.5 dB uploaded WebSDR: **7.5%** versus **0%**.
- QPSK63 at −5 dB uploaded solar: **20%** versus **0%**.
- Crucially, noise-only controls (two ~23-second excerpts, all four modes) emitted **0 chars with DCD**; disabling it emitted **72–164 false chars**.

**Implication:** The PSK/QPSK DCD gate appears overly restrictive under some noisy conditions, but simply removing it is unacceptable. Test improved phase/energy joint detection on held-out captures while explicitly measuring both CER and noise-only false characters. The other priority is improving PSK63 selectivity for nearby stations.

## Reproduction / source validation

- [Staged public-preview runner](../tests/benchmark_psk_freesound_preview.py) and [GitHub Actions](https://github.com/mbiehl66/SSB-Lab/actions/runs/44913541942).
- [Noise-mixing benchmark](../tests/benchmark_psk_noise_stress.py), parameterized for the user's uploaded files.
- Original uploaded WebSDR SHA-256: `cb4f117b3c4adbeb428f00dc51d06622f793400ab6323eb5520c5b94f5f26484`.
- Original uploaded solar SHA-256: `b1c016b390fb63613cea9eb1f1f5d806711f04823aff340f923b2a71e6ce5372`.
- Public-preview SHAs: crowded `487ac243ce00df76cbd2d2ff98759bcbf0d5fc3612e3adb682647b9e5ec87a58`; HF static `c7b40c2a1d96a40535f15a4ee4a3e8cac9159e2cff7b67910efa53805bbd16b4`.

**Limitations:** No independent fldigi baseline was executed, no calibration of signal Eb/N0, no automatic frequency acquisition, and no observed radio transmit spectral purity. Repeated messages on more held-out noise windows and true on-air known-text recordings are required for production acceptance.
