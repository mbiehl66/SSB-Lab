# Frequency/SNR-adaptive RNNoise floor: independent eight-speaker confirmation (2026-11-08)

**Completed, exploratory, not deployed.** This study uses the same **320-update, 2,884,769-parameter custom 8 kHz RNNoise-topology** weights throughout. No neural weights changed. This is not native pretrained Xiph RNNoise.

## Design

- **Fresh test speakers** 2094, 2300, 237, 2830, 2961, 3570, 3575, 4077, disjoint from the source train/validation speakers and all previous six/eight-speaker evaluations. Each contributes >24 seconds of complete LibriSpeech test-clean speech and a 4-second noise-only settling lead; **584 reference words per complete eight-clip SNR/QSB cell**.
- New bandlimited Gaussian-noise seed per speaker (`151008+i`), held fixed across −10/−5/0 dB, QSB on/off and all processors. Speech-only QSB uses independent `191008+i` seeds. Each condition contains 8 clips (48 unique inputs).
- Matched engines: raw (no denoising), supplied DPDFNet-2 8 kHz ONNX, RNNoise with original gain floor **0.10**, RNNoise fixed **0.30** floor, and **adaptive** RNNoise. No dry-signal mixing.
- Adaptive floor is **predeclared before scoring**. It estimates per-band noise from causal incoming noisy features, calculates a local posterior speech/noise evidence proxy, applies a smooth frequency-dependent floor (bounded 0.10–0.48 in 300–1300 Hz and 0.10–0.28 in 1500–3050 Hz), with quick rise / slow fall to protect fading continuity. It never consumes clean test speech, SNR label, reference text or QSB status.
- Whisper **base.en**, beam **2**, English, int8 CPU, no VAD, temperature 0, no carryover, 8→16 kHz ASR resampling. **240 transcripts**. WRR = (N−S−D)/N; WER = (S+D+I)/N. Primary results exclude the single **highest-WER** clip *separately for each processor* (7 remaining); all-eight and strictly paired common-exclusion scores retained.

## Primary WRR (%; higher better, own-worst WER clipped)

| SNR | QSB | Raw | DPDF | RN floor .10 | RN floor .30 | RN adaptive |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 | No | 6.0 | **10.7** | 7.1 | 6.2 | 6.9 |
| −10 | Yes | 3.4 | **10.6** | 5.1 | 5.3 | 5.3 |
| −5 | No | 25.7 | **36.0** | 19.1 | 17.6 | 28.2 |
| −5 | Yes | 20.1 | **33.3** | 21.7 | 27.1 | 24.0 |
| 0 | No | 60.4 | 60.6 | 46.7 | 54.4 | **62.1** |
| 0 | Yes | 49.3 | **55.9** | 47.3 | 50.9 | 50.5 |

## Secondary WER (%; lower better, own-worst WER clipped)

| SNR | QSB | Raw | DPDF | RN floor .10 | RN floor .30 | RN adaptive |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 | No | 109.7 | **100.9** | 136.4 | 136.2 | 137.1 |
| −10 | Yes | 97.6 | **93.1** | 134.8 | 116.5 | 149.5 |
| −5 | No | 88.4 | **72.1** | 88.6 | 92.1 | 82.7 |
| −5 | Yes | 101.3 | **76.6** | 84.9 | 87.2 | 84.3 |
| 0 | No | 45.4 | 45.6 | 59.5 | 51.6 | **45.0** |
| 0 | Yes | 57.8 | **50.7** | 60.2 | 56.5 | 55.5 |

## Robustness and interpretation

- **0 dB, no QSB:** On all eight speakers (no exclusion), adaptive RNNoise WRR **59.4%**, unchanged RNNoise **42.6%**, DPDF **58.7%**. Paired speaker-bootstrap adaptive minus unchanged RNNoise: **+16.78 pp**, descriptive 95% interval **[+9.44,+25.52]**. Adaptive minus DPDF: **+0.68 pp**, **[−5.72,+5.92]**; the nominal DPDF difference is not established.
- **At −5 and −10 dB and with QSB**, the adaptive gain floor did not yield reliable benefits over original RNNoise. At −10 dB, large Whisper insertions produce WER far above 100% despite small WRR differences. DPDF has the largest WRR in five of six headline buckets.
- All-eight WRR (raw, DPDF, original RN, fixed .30, adaptive): −10/no: 5.7, 9.8, 7.2, 6.3, 7.0; −10/QSB: 3.3, 9.6, 5.8, 5.5, 5.5; −5/no: 24.3, 33.0, 19.2, 17.8, 25.7; −5/QSB: 18.3, 30.8, 20.4, 24.1, 22.1; 0/no: 57.7, 58.7, 42.6, 49.5, 59.4; 0/QSB: 47.3, 54.3, 43.2, 46.4, 46.1.
- The strictly paired **common-exclusion** results (identical raw-worst speaker removed from every processor) also preserve the 0 dB/no-QSB gain relative to original RNNoise. They do not establish superiority over DPDF.
- The adaptive mask's mean floor was ~0.30–0.33 below 1300 Hz and ~0.18–0.19 above 1500 Hz across tested SNRs (varying within each recording). This validates a frequency-dependent implementation, **not** reliable benefit in all conditions.
- Causality, floor bounds, band-profile and speaker partition checks passed; **240 distinct scored transcripts and 48 input hashes were audited**, all finite model outputs. Results package contains exact S/D/I, per-clip hypotheses, masks, all-eight/trimmed/paired results and 5,000-resample speaker-bootstrap intervals.

**Limitations:** Only eight new speaker clusters, one Gaussian realization per speaker, audiobook speech rather than labelled real HF SSB, no listener panel, and an initially noise-only four-second interval that facilitates noise-estimator settling. Reporting by excluding a different clip per processor is not a strictly paired effect; check all-eight and common-exclusion results. The adaptive floor must **not** replace DPDFNet in the operational home-station chain on this evidence.

**Artifacts:** The complete experimental package with source/evaluation code and selected listening WAVs was delivered in the ChatGPT project conversation (2026-11-08). Large audio corpora/model binaries deliberately remain outside GitHub. Related antecedent: [gain-floor band diagnosis](GAIN_FLOOR_BAND_DIAGNOSIS.md), [matched full RNNoise WER](MATCHED_BEAM2_WER_8CLIPS.md), and [evaluation protocol](../../docs/ASR_EVALUATION_PROTOCOL.md).
