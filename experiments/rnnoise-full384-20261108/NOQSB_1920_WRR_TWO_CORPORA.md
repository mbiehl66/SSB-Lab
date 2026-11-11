# Full384 RNNoise to 1,920 updates: matched WRR on two speaker-disjoint corpora

**Date:** 2026-11-08. **Completed exploratory training and ASR evaluation; no deployment.** Two 2,884,769-parameter networks, custom experimental **8 kHz RNNoise topology** (NOT native pretrained stock Xiph RNNoise). Full 20-second backpropagation, two matched losses: original spectral/VAD ("legacy") and asymmetric speech-preserving ("asymmetric"). Both resuming from 1,520 checkpoints with complete AdamW state, learning rate 0.0003, batch size 2, identical fourth-pass training examples in the same deterministic order. At **1,920 updates**, both have seen an additional **400 full 20-second updates / 800 newly mixed examples**, and were checkpointed with their optimizer states. No QSB. Training nominal SNR −15…+6 dB.

The fourth set expands from the earlier 500 to **1,333 original source training utterances across the same 32 training speakers**, with new speech combinations and Gaussian seeds 20481108–20481907. It is *new acoustic mixing*, not 833 new source speakers. Training, validation and all test speaker IDs are disjoint.

**Recognition protocol:** same 4-second noise-only lead, Gaussian waveform fixed across processors within each speaker, nominal SNR −10/−5/0/+5 dB, Faster-Whisper base.en **beam=2**, no VAD/text carryover. All RNNoise variants have the same existing frozen adaptive gain floor; DPDFNet uses the supplied unchanged 8 kHz ONNX. Primary word recognition rate **WRR** = (N−S−D)/N; secondary word error rate **WER** = (S+D+I)/N explicitly includes insertions. The full per-clip hypotheses, S/D/I, all-eight, each-method-worst-WER-excluded seven and common-worst paired seven are archived as project artifacts.

## Matched, all-eight WRR (%) on prior test-clean speakers

Eight previously evaluated test-clean narrators (908, 7176, 7729, 8224, 8230, 8455, 8463, 8555), **development-set results**:

| SNR | DPDF | Legacy 1,520 | Asym 1,520 | Legacy 1,920 | Asym 1,920 |
|---:|---:|---:|---:|---:|---:|
| −10 | 8.85 | **9.18** | **10.00** | 8.03 | 6.89 |
| −5 | 20.49 | 22.30 | 23.93 | **25.57** | 25.08 |
| 0 | **47.38** | 45.25 | 43.61 | 45.74 | 43.77 |
| +5 | 65.08 | 67.70 | **69.51** | 69.02 | 63.61 |

The 1,920 models improve at −5 dB on these familiar voices, but the asymmetric model regresses at −10 and +5 dB. A nonmonotonic WRR learning curve persists.

## Matched, all-eight WRR (%) on eight new dev-clean speakers

New narrators 1272, 1462, 1673, 1919, 1988, 1993, 2035, 2078, with fresh Gaussian noise (base seed 928745), **32 unique acoustic clips per processor**, no QSB:

| SNR | DPDF | Legacy 1,520 | Asym 1,520 | Legacy 1,920 | Asym 1,920 |
|---:|---:|---:|---:|---:|---:|
| −10 | 10.78 | 8.33 | 6.21 | 4.58 | **12.25** |
| −5 | **34.15** | 26.80 | 24.02 | 23.20 | 26.80 |
| 0 | **58.99** | 52.29 | 50.65 | 50.65 | 48.37 |
| +5 | **73.69** | 72.39 | 71.41 | **73.69** | 70.10 |

**Corresponding fresh-speaker all-eight WER (%), lower better:**

| SNR | DPDF | Legacy 1,520 | Asym 1,520 | Legacy 1,920 | Asym 1,920 |
|---:|---:|---:|---:|---:|---:|
| −10 | **109.64** | 111.76 | 119.77 | 118.79 | 124.51 |
| −5 | **75.49** | 89.54 | 114.71 | 98.86 | 123.53 |
| 0 | **47.71** | 59.48 | 59.97 | 59.80 | 60.95 |
| +5 | 31.70 | 32.52 | 34.15 | **30.39** | 43.46 |

At −10 dB the 1,920 asymmetric checkpoint produces more correctly recognized reference words than DPDF (**+1.47 percentage points WRR**), but **more total edits**: WER 124.51% vs 109.64%. That WRR difference has a paired speaker-cluster-bootstrap 95% descriptive interval **[−3.40,+7.38] pp** and is not established. At −5 and 0 dB, the 1,920 asymmetric model trails DPDF by −7.35 pp (95% interval [−9.60,−4.58]) and −10.62 pp ([−16.97,−3.51]) WRR respectively. At +5 dB, its WER deteriorates significantly compared with the legacy counterpart (43.46 vs 30.39).

## Interpretation and reproducibility

A separate **96-passage held-out no-QSB feature-loss validation** is recorded in the research package. Feature-loss improvement is not an intelligibility improvement; the stronger training-source diversity has **not yet established consistent WRR generalization**, and the two objectives trade performance across SNRs. This is not a converged native RNNoise implementation.

The analysis was audited against **384 per-processor acoustic transcription records** (192 per corpus = 8 speakers × 4 SNR × 6 processors), recomputed WRR and WER from saved S/D/I, confirmed input identities and 32 conditions per corpus, and validated both complete model+optimizer states. Tests also verified no-QSB features, SHA-256 source/feature fingerprints, no train/validation/test speaker overlap and correct 2,000-frame full-context BPTT.

**Do not promote any new checkpoint into the live DPDFNet chain.** A further scientifically justified extension would add independent original *training* speakers/noise types and use a predeclared WRR/WER selection rule, rather than continue selecting on repeatedly inspected eight-speaker sets.

Source/protocol context: [1,520 learning curve](INDEPENDENT_1520_WRR_AND_FOURTH_PASS.md), [fresh 1,520 dev-clean set](FRESH_DEV_CLEAN_1520_WRR.md), [four-SNR no-QSB protocol](NOQSB_4SNR_PROTOCOL.md), [general WRR/ASR protocol](../../docs/ASR_EVALUATION_PROTOCOL.md). Full Python scripts, optimizer weights, ASR texts and bootstrap scores are delivered in the project download, not GitHub binaries.

## Held-out spectral/gain target validation after 1,920 updates

All **96 fixed speaker-disjoint no-QSB feature-validation passages** were rescored, with identical inputs across checkpoints. Values are *feature target losses, not WRR*; lower is better:

| Checkpoint | Original spectral/VAD loss | Asymmetric combined loss |
|---|---:|---:|
| Legacy 1,520 | 0.28952 | 0.38947 |
| Legacy 1,920 | **0.27960** | 0.38110 |
| Asymmetric 1,520 | 0.29501 | 0.36958 |
| Asymmetric 1,920 | 0.27860 | **0.35723** |

The improved loss does **not** imply improved recognition: asymmetrically trained 1,920 weights lose WRR at 0 and +5 dB on new dev-clean speakers. No WRR convergence criterion is satisfied.
