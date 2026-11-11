# SSB speaker-disjoint WDSP optimisation and confirmation (2026-11-07)

Purpose: test whether WDSP 2.11 Standard can beat direct DPDFNet-2 on **fresh
speakers** after systematic parameter tuning, and whether any gain survives an
independent confirmation set. No deployment decision is made here.

## Environment (as actually run)

|Component|Value|
|---|---|
|Host|macOS 25.6.0 arm64, 10 logical cores / 4 performance cores|
|Python|3.12.9 (uv-managed), venv `.venv`|
|FFTW|Homebrew `fftw 3.3.11` (`/opt/homebrew/lib`)|
|ASR|faster-whisper 1.2.1 + ctranslate2 4.8.5, `base.en` int8, cpu_threads=1|
|DPDF|dpdfnet 0.6.0, `dpdfnet2_8khz.onnx`|
|WDSP|2.11 upstream source, built with `experiments/wdsp-gaussian-20261107/build_port.py`|

Baseline reproduction on the original three speakers at 0 dB
(`--seed-mode reference`, bit-identical mixtures, bit-identical WDSP and DPDF
waveforms vs the published harness):

|Condition|Published|Reproduced here|
|---|---|---|
|unprocessed|48.7 %|49.5 %|
|DPDFNet-2|45.3 %|47.9 %|
|WDSP Standard|42.0 %|48.9 %|
|WDSP Premium|61.4 %|44.7 %|

Signal paths are bit-identical (`np.array_equal` on both DPDF and WDSP 8 kHz
outputs). Residual WER deltas are decoder-environment differences
(ctranslate2 build on this host), not pipeline differences. Single-seed WER
therefore carries ±1–4 pp of decoder noise here, which is why the new protocol
averages three independent noise realisations per condition.

## Protocol

- **Development speakers** (screening + tuning only): 121, 1221, 1284, 1995, 2830, 2961.
- **Confirmation speakers** (locked, never used for tuning): 3570, 4077.
- Excluded: 260, 3729, 7127 (previously used in all earlier experiments).
- Clips: two per speaker, 50–107 s scored passages from `SSB_LibriSpeech_FLAC_75s`.
- Noise: single Gaussian realisation per (clip, SNR, seed), 300–3100 Hz
  Butterworth bandpass, RMS calibrated on the **scored interval**.
- SNR grid: −10, −7.5, −5, −2.5, 0, +2.5, +5 dB; 3 independent seeds per point.
- ASR: beam=5 primary, beam=1 confirmatory; identical model instance settings;
  audio truncated at `eval_start_s` before decoding (matches published harness).
- Frozen protocol artifacts: `work/gaussian_eval/ssb_disjoint_results/protocol/`
  (`config.json`, `mixtures.csv` with SHA-256 of every mixture and measured SNR).

## WDSP parameter controls

The upstream setters were already compiled into the port; this experiment adds a
single adapter (`wdsp_set_params_nnr`) that calls them on the same NNET objects
and never touches weights:

|Axis|Setter|Default|Range|Observed effect at 0 dB|
|---|---|---|---|---|
|`mask_floor_db`|`setFloor_nnet`|−20|−60…0|strong|
|`att_ms`|`setSmooth_nnet`|0|0…500|strong|
|`rel_ms`|`setSmooth_nnet`|0|0…500|strong|
|`tau`|`setTau_nnet`|2.0|0.05…30|weak with alpha=1|
|`alpha`|`setAlpha_nnet`|1.0|0…4|weak|
|`knee_db`|`setKnee_nnet`|10|0…40|none while alpha=1|

## Pipeline stages

1. `screen_wdsp.py` — signal-level sweep of the full 80-combination grid
   (SI-SDR improvement, clean distortion, noise attenuation, noise burstiness).
   **Kept as a diagnostic only.** It cannot drive selection: at stock parameters
   WDSP lowers SI-SDR by 2.4–2.8 dB on every speaker tested, including the three
   speakers where the published ASR experiment showed a 7 percentage-point WER
   gain. SI-SDR penalises the model's global attenuation and therefore
   anti-correlates with WER for this model class. Selection uses ASR instead.
2. `screen_sequential.py` — ASR screening: 7 engines covering every axis
   (`mask_floor` −20/−16/−12 × `attack` 5/20 ms × `release` 100 ms, plus the stock
   anchor), 4 development clips, 0 dB, one seed, beam=1, each clip truncated to a
   40 s scored-anchored window with the reference restricted to that window.
   Resumable: one CSV row is appended per (clip, engine).
3. `run_eval.py --eval develop` — Stage C: 1–2 frozen configurations plus
   stock/DPDF/raw at 0, −5 and +5 dB on development speakers, 2 seeds, beam=5.
4. `run_eval.py --eval confirm` — Step 4: locked confirmation speakers, 7 SNRs,
   3 seeds, all conditions, beam=5 (primary) and beam=1 (confirmatory).
5. `analyze.py <results_dir>` — pooled tables, deltas, bootstrap CIs, decision gate.
6. `noise_only.py` — speech-free attenuation and burstiness per condition.

Execution model: long-lived process pools proved unreliable on this host, so every
long run is a set of **single-condition, single-process, resumable** workers
(`run_single_engine.py`), each appending one CSV row per completed case. Parallelism
comes from launching one process per condition; nothing is lost on interruption.

## Headline result

On the locked confirmation speakers (2 speakers, 2 clips, 3 noise seeds, 7 SNRs,
beam=5, matched cells), DPDFNet-2 beats WDSP Standard at **every** SNR:

| SNR | Raw | DPDFNet-2 | WDSP Std (stock) |
|---|---|---|---|
| −10 | 119.38 | 102.97 | 136.62 |
| −7.5 | 158.46 | 101.64 | 108.51 |
| −5 | 144.21 | 84.51 | 100.72 |
| −2.5 | 88.51 | 69.13 | 72.51 |
| 0 | 63.18 | 53.64 | 58.56 |
| +2.5 | 46.97 | 40.72 | 42.36 |
| +5 | 35.38 | 28.72 | 29.74 |

Frozen candidates (floor −16 / −12 dB, no smoothing) were run on the band SNRs;
they improve on stock (−16 dB: 56.46 at 0 dB, 84.92 at −5 dB, 30.77 at +5 dB) but
still trail DPDFNet-2 on the same matched cells (51.69 / 83.69 / 29.08).

Full tables, paired intervals, noise-only diagnostics and the gate verdict are in
`REPORT.md` (generated by `finalize.py` from the CSVs).

## Discussion

**The published 3-speaker result does not generalise.** On the three reused
speakers, WDSP Standard beat DPDFNet-2 by ~3.3 pp at 0 dB. On speaker-disjoint
confirmation clips it loses by 4.9 pp (58.56 vs 53.64), and it loses at every
other SNR as well, worst at low SNR (−10 dB: 136.62 vs 102.97). The earlier
advantage was speaker-specific, not a model property.

**Parameter tuning moves WDSP in the right direction but not far enough.**
Every attack/release smoothing setting tested made WER worse (19–23 pp), so
smoothing is a dead axis for this model. Mask floor alone has a shallow optimum:
−16 dB gives 56.46 at 0 dB versus 58.56 stock, i.e. +2.1 pp, still 4.7 pp behind
DPDFNet-2 on the same matched cells. −12 dB is worse than stock.

**Dev-set tuning gains did not replicate.** On development speakers the −12 dB
floor closed most of the gap at −5 dB (stock 95.73 → 83.80, DPDF 80.13) and the
−16 dB floor edged past DPDF at +5 dB (27.14 vs 27.56). On the confirmation
speakers the same −12 dB config was the *worst* of the four at −5 dB (92.00 vs
stock 86.46, DPDF 83.69). Screening on six speakers was already enough to
overfit a one-parameter family; only the locked set was predictive.

**The failure mode is insertion, not suppression.** WDSP Standard suppresses
speech-free noise far harder than DPDF (−19.9 dB vs −7.5 dB) but with a burstier
residual (frame-RMS max/median 2.13 vs 1.60). Its transcripts carry 1197
insertions versus 686 for DPDF on the same cells, and 6 clips exceed 50
insertions versus 1. That is consistent with Whisper hallucinating into the
suppressed gaps.

**Decision gate: no candidate qualifies.** All four candidates (stock, −16 dB,
−12 dB, Premium) fail on band gain, low-SNR regression, or insertion stability.
No application change is warranted; the live app is untouched.

## Honest limits

- Screening decisions are in-sample on development speakers; only the confirmation
  run supports a verdict.
- The screening grid is reduced (12 of 80 combinations) because each combination
  costs a full WDSP pass plus a decode; the signal-level proxy that would have
  covered all 80 was shown to anti-correlate with WER and is reported only as a
  diagnostic.
- Two confirmation speakers cannot support speaker-cluster inference; the analysis
  falls back to paired differences when clusters are too few.
- Decoder environment on this host differs from the published run, so absolute WER
  is not byte-comparable; only within-run contrasts are interpreted.
