# Longer no-QSB full384 training: matched legacy and asymmetric objectives (2026-11-08)

**Status:** first 800-mixture training pass completed; further training and independent WRR scoring are ongoing. This is the **2,884,769-parameter custom 8 kHz RNNoise-topology model initialized from scratch**, not stock pretrained native Xiph RNNoise.

## Motivation

Previous continuations to 512 total optimizer updates were substantially undertrained and showed SNR-dependent, nonmonotonic WRR. The +5, 0, −5 and −10 dB no-fading grid and the project’s **primary WRR / secondary WER** rule are unchanged. No production receiver DSP settings have been modified.

## Controlled training design

- **Two loss arms:** original gain/VAD objective versus the separate speech-preserving asymmetric objective.
- **Shared initialization:** the corresponding **512-update** checkpoints from the no-QSB loss experiment, preserving each arm’s model weights and its **AdamW optimizer moments**. Both arms saw the same mixture order and total number of optimizer updates.
- **First non-QSB pass:** 400 updates from the original 320-update source checkpoint, **800 distinct precomputed 20.03-second Gaussian-noise training mixtures**, uniformly randomized nominal SNR −15 to +6 dB. **Both arms reached 720 total optimizer updates**. The first 192 updates (through 512) were completed in the previous chat; the remaining 208 (512→720) were run in this continuation without feature repeats.
- **Second no-QSB pass (separate dataset):** 800 newly generated 20.03-second mixtures with **different Gaussian noise seeds and randomized speech collages**, sampled from the **same 500 original train-clean utterances** (same training speakers). These provide new acoustic combinations, **not independent additional original recordings**. Seeds begin at 20361108, matching mixer target, 800 saved new example IDs and feature SHA-256 checks.
- **Second pass planned training:** 400 additional full-20-second-BPTT updates from the 720 checkpoint, bringing each arm to **1,120 total updates**. Batch size 2, learning rate 0.0003, deterministic common example order seed 20261110, gradient clipping max norm 5. Save separate atomic model+optimizer checkpoints every 40 updates and at milestone updates 920/1120.
- Frozen 96-example **speaker-disjoint feature-validation** split, no QSB, for diagnostic loss only; select by ASR WRR with WER insertion checks, not by minimum gain-target loss alone.

## New independent confirmation corpus

Eight previously unused LibriSpeech test-clean speakers: **908, 7176, 7729, 8224, 8230, 8455, 8463, 8555**. They are disjoint from train, validation, and all earlier main six/eight-speaker test or development groups. Each contributes complete contiguous utterances totaling ~25–40 s plus a four-second noise-only lead. Four nominal input SNR levels **−10, −5, 0, +5 dB**, no fading, new noise seed per speaker (base 892746) shared across processors. **32 matched acoustic input clips**.

Use original raw audio, supplied DPDFNet-2 (ONNX, model 05 identity not confirmed), and both trained loss arms at 512 and 1120 updates. All RNNoise variants use the **same previously frozen causal frequency-adaptive gain floor**, no dry-mix path. Faster-Whisper base.en, **beam 2**, VAD off, no text carry-over, explicit 8→16-kHz resampling.

Primary **WRR** = `100*(N−S−D)/N`; mandatory **WER** = `100*(S+D+I)/N`. Report all eight clips, each engine's own highest-WER sample excluded, and common raw-worst speaker exclusion. Preserve individual ASR hypotheses/S/D/I. Do not treat excess insertions as genuine speech intelligibility.

## Checks and restrictions

- Passed checks of unique 800-example first-pass order, second-pass example IDs/seeds and no-QSB labels, training-validation speaker disjointness, preserved optimizer state and 2,000-frame full-context BPTT metadata, and novel evaluation speaker IDs.
- This is still far below the scale of fully trained native Xiph RNNoise (see https://github.com/xiph/rnnoise); it tests whether substantially more training helps this non-native experimental architecture.
- **No WER/WRR gain is established until the newly trained checkpoint is scored.** Follow-up reports should distinguish development-set trajectories from fresh-speaker confirmation.

Linked earlier data: [512-update no-QSB protocol](NOQSB_4SNR_PROTOCOL.md); [512-update WRR](NOQSB_4SNR_RESULTS_8CLIPS.md); [speech-loss pilot](ASYMMETRIC_LOSS_PILOT_8CLIPS.md); [current evaluation protocol](../../docs/ASR_EVALUATION_PROTOCOL.md).

## Updated checkpoint-selection priority (user decision, 2026-11-08)

The primary scientific/operational priority is **WRR at −5 dB**, not a uniform average across all SNRs. A −5 dB benefit may justify a smaller −10 dB disadvantage, but only after checking its **practical magnitude and uncertainty** on strictly paired speakers. The ranking rules for subsequent analyses are:

1. **Primary:** maximize **all-eight, paired, word-weighted WRR at −5 dB**, compared with the matched legacy-loss checkpoint, DPDFNet and raw. Report speaker-cluster bootstrap uncertainty and the common-seven robustness analysis; do not rank solely on engine-specific seven-clip trimming.
2. **−10 dB safeguard:** report the paired WRR difference and its 95% bootstrap interval. Do not equate a nonsignificant result with proof that a regression is acceptably small. A loss of several percentage points or reliable decline is a warning; a formal noninferiority claim requires a **prespecified practical margin** and enough independent speakers. No margin has yet been approved or estimated; do not silently assume one.
3. **0 dB and +5 dB:** monitor WRR against the current control and raw signal to avoid sacrificing already intelligible speech; consider these constraints and secondary ranking information, not equal-weight optimization terms.
4. **All SNRs:** WER and insertions remain mandatory diagnostics. A WRR improvement accompanied by severe insertion bursts is **not** a validated intelligibility improvement.
5. This ordering applies **prospectively** to new validation / checkpoint selection; previous 8-speaker development scores and comparison results remain unchanged, and should not be portrayed as fresh confirmatory evidence.

The target of 1,120 updates is a training milestone, **not a convergence criterion**. Continue training when held-out −5 dB WRR has not plateaued and no important regression is detected elsewhere; use independent validation cohorts rather than repeatedly selecting on the reserved confirmation speakers.
