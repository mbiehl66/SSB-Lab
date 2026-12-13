# Matched soft-mask / DPDFNet-8 pilot — 2026-12-13

## Status

**Incomplete; no matched weighted-WRR result.** The evaluation started but was stopped after one processed observation. Automatic review rejected continuing the run because it detected an unexpected connection to a Microsoft telemetry endpoint and could not establish the request payload. I did not retry or change settings to bypass that rejection.

The two saved observations are only one clip at −10 dB: the NR-off row is a hit from the frozen Git cache; the prior app startup filter row was newly transcribed. Neither row supports a system-level conclusion. No weighted score is reported for this partial run.

## Protocol and proposed comparison

The active primary score is weighted-WRR v2, pooling counts within each SNR and applying fixed weights: −10 dB 10%, −5 dB 32.5%, 0 dB 32.5%, +5 dB 20%, and +10 dB 5%. The selected Git data are the frozen four-speaker development pilot (121, 1221, 1284, 1995), with 85 reference words per SNR and Gaussian noise seed 0. This set is a development screen, not a final holdout.

The planned matched paths were raw/NR-off; the prior app startup state (spectral stage at strength 0.30); the prior app compound ladder level 4 (mask 0.25, spectral 0.50, two-frame Wiener 0.10); the new app soft mask at default level 3 (strength 0.144444…); and the bundled SSB-trained DPDFNet-8 step-1000 model. The three app paths use the real 48 kHz worklet source, with the dataset’s existing 300–3100 Hz passband, blanker, notch, and time gate disabled. DPDFNet-8 uses the app’s stateful 48→16 kHz streaming adapter.

The prior app chain is a software baseline. The protocol contains no audio captured from the physical IC-7300, so this pilot cannot establish performance against the radio’s firmware.

## Existing Git results reweighted with v2

The repository already contains the earlier 15-position software dial calibration on the same four-speaker, seed-0 Gaussian pilot. Reweighting its committed pooled counts with the active v2 weights gives:

| Existing software path | Weighted WRR v2 | Weighted WER v2 |
|---|---:|---:|
| NR off | 40.5294% | 72.0882% |
| Earlier 15-position dial profile | 48.5000% | 67.7647% |

These are reanalysed historical rows, not results from the interrupted matched run and not measurements of the physical radio. The source is `experiments/nr-dial-calibration-20261211/wrr_summary.csv`.

The separate recorded-RFI stress experiment reports 79.8235% for its reference and 77.4412% for its candidate under v2. It uses different speech and noise material and is not comparable as a ranking against this Gaussian pilot. The distinct noise sets explain why its scores sit in a different range; they do not establish which filter is better on this matched pilot.

## Partial observation

At −10 dB for speaker 121, the prior app startup spectral-only state scored N=14, S=14, D=0, I=14 (WRR 0%, WER 200%) on one passage. The corresponding NR-off observation was retrieved from the committed cache and scored N=14, S=14, D=0, I=34. This single case is preserved only as a trace of the interrupted run.

## Runtime and provenance

The Whisper model and tokenizer hashes match the frozen protocol, and CTranslate2 was brought to the protocol’s 4.8.4 version. The local SciPy version was 1.18.1; the historical experiment manifest records 1.17.0. The frozen NR-off audio keys matched the existing cache, but the processed comparison did not complete. Model, source archive, worklet, and protocol hashes are in `manifest.json`.

The Microsoft connection has since been identified as most likely coming from ONNX Runtime 1.31.1's bundled 1DS telemetry. Its installed binary contains the OneCollector endpoint, and the installed privacy document says official Linux builds send runtime trace events by default. The automatic review did not expose the attempted request body, so its exact fields remain unknown. See `TELEMETRY_DIAGNOSIS.md`.

## Next step

The application neural backend and evaluation runner now set ONNX Runtime's documented pre-initialization opt-out, `ORT_DISABLE_TELEMETRY=1`. The interrupted evaluation has not been restarted. No score should be inferred from this incomplete artifact.
