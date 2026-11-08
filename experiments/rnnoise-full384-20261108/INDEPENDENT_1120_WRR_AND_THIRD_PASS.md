# Full384 RNNoise independent eight-speaker WRR after 1,120 updates (2026-11-08)

**Research status:** completed beam-2 validation of both 1,120-update networks on a previously unused eight-speaker set, plus current third-pass training progress. These are development/confirmation signals, **not a demonstration of convergence or production certification**.

## Protocol

Eight held-out LibriSpeech test-clean speakers **908, 7176, 7729, 8224, 8230, 8455, 8463, 8555**; 32 matched audio mixtures across **−10/−5/0/+5 dB** no-QSB input. The same speakers and noise waveforms were used for all methods: raw mixture, DPDFNet-2, legacy-loss 512, asymmetric-loss 512, legacy-loss 1120, asymmetric-loss 1120. All RNNoise variants use a frozen common causal adaptive gain floor. These models are **custom 8 kHz full384 RNNoise topology** trained from scratch, **not** native stock Xiph RNNoise.

Whisper base.en, beam 2, no VAD or prompt carry-over. Primary WRR = 100 × (N − substitutions − deletions)/N; mandatory WER = 100 × (substitutions + deletions + insertions)/N. All eight samples and each-processor's single worst-WER-sample-excluded seven are both retained. Because own-worst exclusions can remove different speakers, use all-eight or identical-speaker comparisons for causal model contrasts.

## All eight speakers: WRR (%) — higher better

| SNR | Raw | DPDF | Legacy 512 | Asymmetric 512 | Legacy 1120 | Asymmetric 1120 |
|---:|---:|---:|---:|---:|---:|---:|
| −10 dB | 2.62 | 8.85 | 7.87 | 7.05 | 8.03 | 7.05 |
| −5 dB | 11.64 | 20.49 | 16.56 | 24.92 | 23.44 | 23.61 |
| 0 dB | 39.67 | 47.38 | 42.13 | 40.66 | 44.43 | 46.72 |
| +5 dB | 66.89 | 65.08 | 68.03 | 65.57 | 65.08 | 67.21 |

## All eight speakers: WER (%) — lower better

| SNR | Raw | DPDF | Legacy 512 | Asymmetric 512 | Legacy 1120 | Asymmetric 1120 |
|---:|---:|---:|---:|---:|---:|---:|
| −10 dB | 102.30 | 142.79 | 122.95 | 110.00 | 123.61 | 114.10 |
| −5 dB | 120.33 | 108.52 | 104.10 | 110.82 | 120.98 | 103.28 |
| 0 dB | 72.13 | 65.90 | 66.89 | 70.66 | 66.39 | 66.72 |
| +5 dB | 40.82 | 41.15 | 36.72 | 40.98 | 41.48 | 41.15 |

## Each-method own-worst-WER seven: WRR (%) — for standard headline reporting

| SNR | Raw | DPDF | Legacy 512 | Asymmetric 512 | Legacy 1120 | Asymmetric 1120 |
|---:|---:|---:|---:|---:|---:|---:|
| −10 dB | 2.25 | 9.18 | 6.39 | 7.30 | 7.53 | 6.55 |
| −5 dB | 11.32 | 22.26 | 18.23 | 24.72 | 24.72 | 23.72 |
| 0 dB | 44.36 | 51.32 | 46.24 | 43.42 | 48.50 | 48.87 |
| +5 dB | 70.11 | 68.61 | 71.43 | 69.17 | 69.36 | 70.11 |

**Interpretation:** Additional training from 512→1120 updates does not improve WRR monotonically. Legacy improves at −5 (+6.89 pp) and 0 (+2.30 pp), but loses at +5 (−2.95 pp). Asymmetric improves at 0 (+6.06 pp) and +5 (+1.64 pp), is unchanged at −10, and slightly worsens at −5 (−1.31 pp). At −5 dB both 1120 models exceed DPDF in WRR on these specific eight speakers, **but** this is not established statistically, and the legacy 1120 model has notably more ASR insertions than DPDF, with WER 120.98% vs 108.52%. At −10 DPDF has the highest WRR, although high insertion counts make its WER 142.79%. WRR alone does not penalize hallucinated words.

## Ongoing third 800-mixture pass

Both matched branches finished the second pass at **1,120 optimizer updates**, preserving complete model and AdamW checkpoints, then began a **third set of 800 non-QSB, 20-second mixtures** with new Gaussian noise and utterance selections from the existing speech-source pool. The intended third-pass endpoint is **1,520 updates per branch** (batch size 2, 20-second BPTT, no QSB). Separate `legacy_epoch3_latest.pt` and `asymmetric_epoch3_latest.pt` files and logs preserve resumption state; **the last explicitly inspected progress checkpoint was 1,240 total updates** per model, with 240/800 newly generated acoustic mixtures consumed. These are new *mixtures*, not new independent speakers. Training completion and performance at 1520 have **not** yet been verified.

### Reproducibility

Local project artifacts: `/mnt/data/ssb_noqsb_longtrain_20261108/results_confirmation.csv`, `scores_{raw,dpdf,legacy512,asymmetric512,legacy1120,asymmetric1120}.json`, `confirm1120.log`, `legacy_1120.pt`, `asymmetric_1120.pt`, `epoch3_*.log`, and `third_epoch_* / epoch3_* feature archives`. Original user-supplied speech and noise files and large binary weights are **not included in this source-only GitHub repository**. No production changes.

See [long training protocol](LONG_NOQSB_TRAINING_720_TO1120.md) and [ASR evaluation protocol](../../docs/ASR_EVALUATION_PROTOCOL.md).
