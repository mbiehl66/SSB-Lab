# WDSP Standard and Premium versus DPDFNet-2 — Gaussian-only SSB WER experiment

**Date:** 7 November 2026. **Status:** complete main matched-noise experiment; exploratory, not production-certified.

## Motivation

The earlier RNNoise and radio-trained RNN benchmarks contained anomalous −5 dB WER results, some amplified by an SNR-dependent Gaussian random seed, as well as large Whisper insertion bursts. This test removes solar noise entirely, changes only the Gaussian amplitude over the SNR grid, and compares two genuine WDSP 2.11 pretrained HF speech denoisers against an independently rescored DPDFNet-2 benchmark.

## Pretrained models and native-port verification

Original archive: `OpenHPSDR-wdsp-master.zip`, `wdsp 2.11/Source` by Warren Pratt, NR0V. Standard is model slot 0 (16,32,48,64 encoder channels, hidden 32, deep filtering order 5, original binary 2,098,944 bytes). Premium is slot 1 (24,48,72,96 channels, hidden 48, order 5, original binary 4,682,240 bytes). Both run 16 kHz audio, FFT 512, hop 256, one lookahead frame. Built-in `nnr_model_0.c` and `_1.c` bytes were exported unchanged to native `WDSPNN` model files. We did **not** train or modify any neural weights.

The native `nnet.c`, `nnr.c`, `nnio.c` code is compiled as an isolated Linux test library, excluding Windows-only SDR host control functions. The sole addition is an identity-mode validation adapter. Both models load and execute natively. Five unit tests passed. The reported WDSP block delay was 818 samples, but a measured sample-domain displacement of **562 samples at 16 kHz (35.125 ms)** was confirmed with model identity mode; this displacement was removed for ASR. A passband-limited identity clip had correlation >0.9999999 after alignment. WDSP was used with a −20 dB neural mask floor and its other native defaults; no model parameter optimization on the scored test signals.

## Protocol

Exactly three long LibriSpeech `test` speech recordings from the previous paired SSB benchmark, pooled 536 reference words per noise/SNR condition, used throughout. Each clean sample is resampled to 8 kHz and limited once to 300–3100 Hz with the existing causal fifth-order Butterworth SOS receiver bandpass. Deterministic bandlimited Gaussian noise is added at −10, −5, 0 and +5 dB, using the **same Gaussian noise waveform at every SNR for a given speaker**. Unlike the old pilot, SNR is not included in the RNG seed. Scored-passage SNR is recorded per condition. No Wiener mask, spectral suppressor, dry/wet mixing, impulse blanker, or solar-noise material is included.

WDSP input is resampled 8 → 16 kHz and outputs back 16 → 8 kHz, sample-aligned at the native callback output. Raw and DPDF are rescored in the same Python process/ASR configuration as WDSP. Faster-Whisper base.en (`wisper.zip`), beam=5, temperature=0, `condition_on_previous_text=False`, VAD disabled, 16 kHz recognition input. The reference transcript and full hypothesis are retained, and substitutions, deletions and insertions are verified via Levenshtein. WER >100% can occur from insertions; it is not an acoustic audibility score.

## Main results (WER %, pooled over three speakers)

| Gaussian SNR | Raw | DPDFNet-2 | WDSP Standard | WDSP Premium |
|---:|---:|---:|---:|---:|
| −10 dB | 111.01 | 113.62 | 137.31 | 131.53 |
| −5 dB | 110.82 | **72.01** | 80.60 | 90.30 |
| 0 dB | 48.69 | 45.34 | **41.98** | 61.38 |
| +5 dB | 25.93 | 21.64 | 25.37 | **20.90** |

Pooled over all four SNR conditions (2,144 repeated reference-word instances per model): DPDF 63.15%, WDSP Standard 71.32%, WDSP Premium 76.03%, raw 74.11%. WDSP Standard achieved lower WER than DPDF in 6/12 individual speaker/noise-condition pairs, and Premium in 6/12 (one additional tie). At **0 dB Standard improved on DPDF for all three voices**, with 225 total ASR errors versus 243 (18 fewer, 3.36 percentage points). At +5 dB Premium narrowly improved on DPDF, 112 versus 116 errors, which is insufficient to select it. Neither WDSP network beat DPDF in pooled WER at −5 or −10 dB.

At −5 dB the major differences were insertions: DPDF S320/D21/I45, Standard S355/D11/I66, Premium S309/D16/I159. Premium’s extra 114 insertions relative to DPDF are a principal reason it loses WER at −5 despite fewer substitutions.

## Additional −7.5 and −2.5 dB results (one speaker only)

These are diagnostic, **not** pooled three-speaker estimates. With noise waveform held fixed, beam-5 Whisper unprocessed WER was 133.51% at −10, 203.72% at −7.5, 144.68% at −5, 79.79% at −2.5, and 47.34% at 0 dB. The −7.5 dB raw WER included **208 insertions**, proving the SNR discontinuity is not solely due to different Gaussian noise realizations.

| SNR | Raw | DPDF | WDSP Standard | WDSP Premium |
|---:|---:|---:|---:|---:|
| −7.5 dB | 203.72 | 103.72 | 127.66 | **90.43** |
| −2.5 dB | 79.79 | 64.36 | **59.04** | 61.17 |

## Noise-only diagnostic

On an eight-second speech-free bandlimited Gaussian noise control, measuring output RMS from seconds 2–8, WDSP Standard attenuated **19.47 dB** and Premium **18.61 dB** at all three tested input RMS levels (0.005, 0.025 and 0.100). These are noise-only reductions, not in-speech SNR improvements. Output-level matching was not performed in the ASR comparison.

## Limitations and provisional decision

1. Only three repeated test narrators and one principal Gaussian realization per speaker; exploratory validation of a second noise seed around 0 dB is reported separately where available.
2. The tested models have an original WDSP −20 dB floor and native settings. These are not exhaustively optimized for SSB consonant protection, and WDSP's independent attack/release controls remain unoptimized.
3. Gaussian noise does not represent all HF interference; solar noise is intentionally excluded per user direction because the existing radio front end handles it.
4. Whisper can hallucinate or repeat phrases under low SNR; report S, D, I and sensitivity to decoding settings. Listening validation is still necessary.
5. Sample-domain processing displacement is 35.1 ms for the isolated callback wrapper; the SDR host and Raspberry Pi end-to-end latencies have **not** been measured.

**Recommendation:** retain direct DPDF for Gaussian SNR ≤ −5 dB. WDSP Standard is a promising SNR-conditional candidate around 0 dB but must be retested with independent noise realizations and new speakers before integration. A bypass or alternative processing choice at +5 dB should be based on confirmation WER and user listening, not this small benchmark. No live application settings were changed.

## Independent Gaussian-seed replication at 0 dB (same speakers)

After the initial matched-noise evaluation, we generated a second independent Gaussian waveform for each of the same three speakers, holding SNR at 0 dB and reprocessing and re-transcribing all four engines without parameter changes. This is a **noise-seed** replication only, not a new-speaker test.

| Processor | Initial WER (%) | Independent-seed WER (%) | Independent-seed errors / 536 |
|---|---:|---:|---:|
| Raw | 48.69 | 53.36 | 286 |
| DPDFNet-2 | 45.34 | 43.66 | 234 |
| WDSP Standard | **41.98** | **42.35** | 227 |
| WDSP Premium | 61.38 | 44.96 | 241 |

Across the two seeds (1,072 reference-word instances per model, but only 3 unique speakers), Standard made 225+227=452 errors (42.16% WER); DPDF made 243+234=477 errors (44.50% WER). Standard won by 25 errors (2.33 percentage points). It improved on DPDF on all three voices in the initial seed and two out of three in the confirmation seed. The effect is promising but small, and the repeats are not independent speaker clusters. Do **not** declare general superiority or change the live 0 dB preset without further validation.

## ASR beam-size sensitivity diagnostic

One speaker's **unprocessed** audio, fixed waveform and exact ASR model, was rescored with beam=1 versus beam=5. All other Whisper settings were unchanged. This test confirms that several large SNR-WER anomalies are **decoding-instability artifacts**, not necessarily abrupt changes in the audio's intelligibility.

| Matched Gaussian SNR | Beam=1 WER | Beam=5 WER | Beam=1 inserts | Beam=5 inserts |
|---:|---:|---:|---:|---:|
| −10 dB | 95.74% | 133.51% | 0 | 73 |
| −7.5 dB | 89.89% | 203.72% | 2 | 208 |
| −5 dB | 77.13% | 144.68% | 12 | 115 |
| −2.5 dB | 66.49% | 79.79% | 10 | 29 |
| 0 dB | 53.72% | 47.34% | 10 | 6 |

Beam=1 mostly restores an approximately monotone response from −10 to −2.5 dB on this clip, but has worse WER at 0 dB. This does **not** prove beam=1 is generally better. For future work, use at least two prespecified decoding configurations (or two ASR models) and report per-noise/SNR WER, S/D/I, and insertion-instability diagnostics without silently selecting the best ASR setting after examining a recording.

## Speaker-disjoint replication at 0 dB (8 speakers, beam 5)

The 0 dB advantage above was measured on three speakers from the previous paired
benchmark — the set the current protocol excludes (`PREV_SPEAKERS`). It was
therefore re-tested on the speaker-disjoint protocol: 6 development + 2
confirmation speakers, 2 clips each, 3 noise seeds, 0 dB, beam 5, `base.en`,
identical 300-3100 Hz mixtures (SHA-256 verified identical across engines),
8,931 reference-word instances per processor.

| processor | WER % | WRR % | DR % | S / D / I |
|---|---:|---:|---:|---|
| unprocessed | 64.43 | 45.57 | 4.21 | 4485 / 376 / 893 |
| DPDFNet-8, 100 % | 42.41 | 62.09 | 3.57 | 3067 / 319 / 402 |
| DPDFNet-8, 95 % wet (app default) | **40.75** | **63.76** | 2.65 | 3000 / 237 / 402 |
| WDSP Standard (native −20 floor) | 55.01 | 52.08 | 2.77 | 4033 / 247 / 633 |
| WDSP Standard, −16 floor | 55.60 | 51.91 | 2.91 | 4035 / 260 / 671 |

Per-speaker WRR (%):

| speaker | unproc | DPDF-8 | DPDF-8 95 % | WDSP Std | WDSP −16 |
|---|---:|---:|---:|---:|---:|
| 121 | 57.2 | 67.8 | 68.6 | 58.6 | 56.6 |
| 1221 | 70.3 | 84.2 | 81.3 | 69.3 | 70.8 |
| 1284 | 48.3 | 59.3 | 63.6 | 52.0 | 51.8 |
| 1995 | 35.2 | 66.5 | 67.7 | 49.3 | 50.5 |
| 2830 | 53.4 | 62.4 | 64.9 | 53.4 | 53.8 |
| 2961 | 29.0 | 52.4 | 52.9 | 44.2 | 41.6 |
| 3570 | 47.0 | 56.4 | 63.3 | 54.4 | 54.0 |
| 4077 | 36.8 | 54.3 | 54.0 | 42.6 | 43.2 |

Paired per clip, DPDFNet-8 minus WDSP Standard: **+10.1 pp mean WRR (sd 5.7),
15/16 clips**; the single loss is `test_3570_5695_0001` (−1.4 pp). WDSP Standard
beats unprocessed on 7/8 speakers.

**The earlier 0 dB advantage does not replicate.** On the disjoint set WDSP
Standard is 12.6 pp behind DPDFNet-8 in WER and 10.0 pp behind in WRR, and 11.7 pp
behind the deployed 95 % blend. The −16 floor is not better than the native −20
floor (0.2 pp, inside noise). WDSP's error profile is substitutions (4033 vs 3067)
and insertions (633 vs 402), not deletions (247 vs 319): it is not
over-suppressing, it is failing to separate speech from noise.

Reproduce:

```
.venv/bin/python experiments/ssb-speaker-disjoint/run_eval.py --eval develop \
  --snrs 0 --seeds 3 --beam 5 --jobs 4 \
  --engines unprocessed dpdfnet8 dpdfnet8_blend:wet=0.95 wdsp_standard \
            wdsp_standard:mask_floor_db=-16.0 \
  --out-name stagec_wdsp_dpdf_develop
# then the same with --eval confirm --out-name stagec_wdsp_dpdf_confirm
```

### The floor axis is inert on real receiver static

Speech-free 8 s window of `data/radio_real/noise_only/radio_static.wav`,
RMS-matched, output measured after a 2 s warm-up:

| processor | noise attenuation |
|---|---:|
| WDSP Standard, −20 floor | 3.96 dB |
| WDSP Standard, −16 floor | 3.95 dB |
| DPDFNet-8, 100 % | 59.58 dB |
| DPDFNet-8, 95 % wet | 25.99 dB |

The 1.86 dB floor difference seen on flat Gaussian noise (17.34 vs 15.48 dB) does
not transfer to coloured receiver static: the mask never reaches the floor, so
−20 and −16 are indistinguishable. The listening difference is the engine, not
the floor — WDSP passes the static at −4 dB while the shipped 95 % blend removes
26 dB of it.

## Updated research recommendation

For weak Gaussian speech (−10 to −5 dB), DPDF remains the more credible neural model, although at −10 dB all processors suffer very high and unstable ASR WER. At 0 dB the earlier three-speaker advantage did **not** survive the speaker-disjoint replication: on 8 speakers WDSP Standard is 10.0 pp behind DPDFNet-8 in WRR (15/16 clips) and 11.7 pp behind the deployed 95 % blend. WDSP Standard still beats unprocessed at 0 dB (+6.5 pp WRR), but it is not a candidate to replace DPDF. For +5 dB, WDSP Premium has a nominal advantage of just four edits in the initial seed and should not be promoted on that evidence. Across the overall four-anchor grid, DPDF has the lowest WER. Future parameter work on WDSP attack, release, and mask-floor must avoid tuning to the same speakers used for evaluation; the 0 dB reversal is a direct example of a three-speaker result that did not generalise. Preserve DPDF as the live default.