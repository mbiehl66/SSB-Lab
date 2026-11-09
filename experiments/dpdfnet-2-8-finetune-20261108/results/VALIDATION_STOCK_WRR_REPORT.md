# DPDFNet-2 stock baseline on fixed training-validation speakers

This 8-speaker validation corpus is **separate** from the 32 held-out final-test clips and contains 549 reference words at each of four SNRs. It was generated with the `SSB_transcripts.zip` references and two original validation utterances per speaker. The published **stock** DPDFNet-2 8-kHz ONNX model was run via local reproduction of the official streaming front-end (official numerical parity was not independently checked). The scoring protocol uses Faster-Whisper base.en, beam=2, VAD off, 8→16 kHz, 4-second noise-only pre-roll removed. **Neither neural architecture has yet been fine-tuned.**

| Nominal SNR | Uncapped stock WRR | Frozen-cap stock WRR | Uncapped stock WER | Frozen-cap stock WER | Cap |
|---:|---:|---:|---:|---:|---:|
| -10 dB | 4.37% | 3.64% | 122.40% | 113.84% | 15 dB |
| -5 dB | 20.77% | 18.58% | 97.81% | 99.64% | 15 dB |
| +0 dB | 54.64% | 52.46% | 50.46% | 54.10% | 20 dB |
| +5 dB | 73.77% | 75.23% | 30.05% | 27.14% | 30 dB |

**stock_dpdf2 prespecified weighted WRR:** 32.27%; **weighted WER:** 83.19%.

**stock_dpdf2_capped prespecified weighted WRR:** 31.07%; **weighted WER:** 81.64%.

The 15-dB post-model floor reduced WRR at −10 and −5 dB. At 0 dB, the 20-dB floor reduced WRR on these validation speakers, while cap30 at +5 dB increased WRR. This does **not** justify changing a frozen ceiling based on the final test set. The historical limits are maximum permitted suppression targets to investigate, rather than universally optimal settings. True adaptive live selection still requires a separately validated SNR estimator and real-radio recordings. The independent test values are documented in `STOCK_DPDF2_CAP_REPORT.md`; no DPDFNet-8 weights or training results are implied.