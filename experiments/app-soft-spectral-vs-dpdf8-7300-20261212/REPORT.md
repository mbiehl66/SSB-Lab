# App soft spectral filter comparison — 2026-12-12

## Scope

This run evaluated the current SSB Speech Lab app worklet's soft spectral stage against NR-off and the repository's NR5-like reconstruction. It used the frozen four-speaker ASR screen at seed 0. Each SNR contains 85 scored reference words across four utterances.

The direct DPDFNet-8 inference was stopped by the execution safety review after ONNX Runtime attempted to contact an external Microsoft telemetry endpoint. The payload could not be confirmed as metadata only, so this report contains no new DPDFNet-8 score. The historical DPDFNet-8 result below is from a different benchmark and is not a head-to-head result.

## Method

- Git base: `993a31b4132f359ee841df2e93bba69230e1cc6b`; app worklet: `app/SSB_Speech_Lab_v4_2_0/worklets/live_worklet.js`, blob `d017115d74b155955ae933cf75be2c75db6605c5`.
- Input/test protocol: `evaluation/ssb-v1/protocol.json`; cases 121, 1221, 1284, 1995; Gaussian noise seed 0; SNRs +15, +10, +5, 0, -5, -10 dB. The weighted metric excludes +15 dB and uses -10/-5/0/+5/+10 dB weights 10/32.5/32.5/20/5%.
- The input was already band-limited to 300–3100 Hz by the protocol. Receiver bandpass, blanker, and notch processing were disabled to isolate the noise suppressor. The 48 kHz regular worklet path was used; its 2048-sample output delay was removed before scoring. The worklet's default 95% processed mix was retained.
- Soft spectral settings tested: level 3 (app default, strength 0.14444), level 7 (strength 0.65), level 10 (strength 1.0). These are the current app's scale mapping; only the control progression was informed by the IC-7300 calibration curve.
- ASR used the frozen model and tokenizer hashes, Faster-Whisper 1.2.1, int8 CPU, beam 2, temperature 0, no VAD, no previous-text conditioning. Runtime CTranslate2 was 4.8.5 (the frozen protocol specifies 4.8.4), NumPy 2.5.4 and SciPy 1.18.1. All 24 NR-off error-count records matched the Git baseline cache exactly.
- “NR5-like 50% dry reconstruction” reproduces the repository's 48-tap leaky LMS approximation (delay 8, μ=0.16, retention .99995, 50% dry). It is not verified IC-7300 firmware and was not recorded from the physical radio.

## Results

The primary outcome is weighted word recovery rate (WRR), calculated as `100 × (N − S − D) / N`. Insertions do not enter WRR. The weighted result excludes +15 dB and uses -10/-5/0/+5/+10 dB weights of 10/32.5/32.5/20/5%.

| Method | -10 dB | -5 dB | 0 dB | +5 dB | +10 dB | Weighted WRR |
|---|---:|---:|---:|---:|---:|---:|
| NR off | 0.00% | 14.12% | 47.06% | 80.00% | 92.94% | 40.53% |
| Soft spectral, level 3 (default) | 8.24% | 18.82% | 56.47% | 68.24% | 84.71% | 43.18% |
| Soft spectral, level 7 | 9.41% | 27.06% | 54.12% | 68.24% | 88.24% | 45.38% |
| Soft spectral, level 10 | 5.88% | 22.35% | 52.94% | 71.76% | 87.06% | 43.76% |
| NR5-like 50% dry reconstruction | 2.35% | 20.00% | 57.65% | 80.00% | 89.41% | 45.94% |

Among the three soft spectral settings tested, level 7 had the highest weighted WRR (45.38%), 4.85 percentage points above NR off. The NR5-like reconstruction scored 45.94%, 0.56 points above level 7. The default level 3 scored 43.18%, 2.65 points above NR off.

The SNR pattern is mixed: soft spectral processing raises WRR at -10, -5, and 0 dB, while NR off leads at +10 dB. At +5 dB, level 10 leads among the soft spectral settings. These are descriptive results from four utterances and one noise realization; they do not establish statistical significance or the best setting across the full slider.

The per-clip error counts, including insertions as a diagnostic, remain in [comparison_summary.csv](comparison_summary.csv). Weighted summary values are in [comparison_weighted.csv](comparison_weighted.csv).

## DPDFNet-8 context in Git

The app exposes the SSB-trained 16 kHz DPDFNet-8 model, SHA-256 `cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37`. The Git fine-tuning report gives streaming WRR by SNR of 19.1, 40.5, 64.9, 80.8, and 89.5% at -10, -5, 0, +5, and +10 dB. Reweighted to the current 10/32.5/32.5/20/5 profile, that is 56.80%. It was measured on a separate seven-speaker, three-seed benchmark, so it cannot be ranked directly against this four-speaker screen. See [the DPDFNet-8 fine-tuning report](../dpdfnet-ssb-finetune-20261109/README.md).

## Limits

This is a development screen of four utterances and one Gaussian noise realization, not a final holdout or a significance test. The physical IC-7300 filter was not measured; the NR5-like software reconstruction is only a proxy. A same-protocol DPDFNet-8 head-to-head remains outstanding because the inference attempt triggered the unverified telemetry call described above.
