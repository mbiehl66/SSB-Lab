# Full-width RNNoise-topology capacity test (8 November 2026)

**Study status:** full-width network training and eight-speaker ASR confirmation underway; do not interpret this protocol as evidence of an intelligibility gain.

## Model and limits
- Full Xiph PyTorch **topology**: conditioning width 128, 3 GRUs with 384 units, 2,884,769 trainable parameters; compact comparison uses 32/64 and 95,841 parameters.
- **Non-native frontend:** both prototypes use the earlier SSB Speech Lab **custom 8 kHz / 65-dimensional spectral features**, *not* Xiph's real 48 kHz native RNNoise feature extractor, pitch processing, or native compiled model. A result here tests width within this custom pipeline. **Do not deploy the PyTorch checkpoint as native RNNoise.**
- Continuous 20.03-second sequences and recurrent state carried across four successive 5-second truncated-backpropagation chunks. Reset only at the start of a fresh independent passage.
- Source corpus: 500 training utterances from 32 speakers and 110 validation utterances from 8 disjoint speakers; 800 distinct Gaussian mixed training passages and 96 validation passages. Training nominal SNR −15 to +6 dB; QSB branch (if trained) uses 35% simulated fading.
- CPU-only training; optional CUDA mode in reproducibility script. Checkpoint chosen on validation feature-loss, never held-out WER.

## Prespecified eight-clip validation
- **Eight disjoint, previously unused test-clean speakers:** 1089, 1188, 121, 1221, 1284, 1320, 1580, 1995. One >23-second complete-utterance passage per speaker with a 4-second noise-only settling lead.
- 3 nominal SNR levels (−10, −5, 0 dB) × two test conditions (no QSB, intermittent speech-only QSB). Identical audio, bandlimited Gaussian noise waveform and test speakers across models; 48 acoustic clips, 562 reference words per bucket.
- Faster-Whisper base.en, **beam=2**, VAD disabled, no text carry-over, explicit resample 8→16 kHz; score substitutions/deletions/insertions.
- Primary descriptive report: pool WER from **seven of eight** clips after dropping the largest individual WER in each processor/SNR/QSB bucket. ALSO retain untrimmed eight, worst-sample identity, and common-exclusion seven using the raw baseline's worst speaker removed from every model.
- Compare raw, DPDFNet-2 (supplied 8-kHz ONNX, not verified as continuity model-05), compact network(s), full network. The DPDF model is unchanged.

## Limitations
This capacity comparison is neither native RNNoise training nor a demonstration of convergence. Upstream recommends at least 10,000 × 20-second feature sequences and about 75,000 parameter updates for its native implementation. Acoustic conditions are Gaussian simulations, not annotated live SSB. Only eight test speakers; WER at very low SNR is vulnerable to ASR deletions and hallucinated insertions. No production changes.

Reference: https://github.com/xiph/rnnoise
