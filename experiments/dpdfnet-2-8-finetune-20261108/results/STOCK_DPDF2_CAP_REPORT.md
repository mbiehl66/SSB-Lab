# Stock DPDFNet-2 post-model ceiling baseline — 32 held-out clips

This study is **not training** and does not include DPDFNet-8. It uses the supplied published stock DPDFNet-2 8-kHz ONNX model, on eight unseen test-clean speakers × four SNRs. Faster-Whisper base.en, beam=2, VAD off, no text carryover, 8→16 kHz. The four-second noise-only pre-roll is excluded from ASR scoring in all three conditions. N=540 words per SNR. This new clean scoring protocol replaces the prior scorer that included noise pre-roll.

| SNR | Raw WRR | Stock WRR unrestricted | Stock WRR with ceiling | Stock WER unrestricted | Stock WER with ceiling | Post-model ceiling |
|---:|---:|---:|---:|---:|---:|---:|
| -10 | 0.00% | 3.33% | 2.96% | 134.63% | 166.11% | 15 dB |
| -5 | 3.15% | 9.26% | 6.11% | 94.63% | 120.19% | 15 dB |
| +0 | 20.19% | 28.33% | 30.74% | 89.26% | 76.85% | 20 dB |
| +5 | 54.07% | 57.59% | 57.41% | 61.48% | 49.63% | 30 dB |

**Interpretation:** The previously studied suppression ceilings are not a general WRR improvement in this new Gaussian-only test set. At −10/−5 dB, the 15-dB floor reduced WRR and increased WER and insertions; at 0 dB, cap20 raised WRR and reduced WER; at +5 dB, cap30 left WRR approximately unchanged but reduced WER via fewer insertions. These are a different speech dataset and benchmark method from the 2026-11-06 ceiling study; do not retune the ceiling on this final-test set. WRR=100×(N−S−D)/N, WER=100×(S+D+I)/N; both must be reported.

The caps are 16-kHz STFT post-model floors aligned to raw audio, **not** a model-internal suppression control and not a time-domain dry mix. Their use with the known simulated SNR is an **oracle research analysis**, not an adaptive live-SNR estimator. The −10 dB ceiling remains an unvalidated conservative extrapolation. Validate on new real-radio recordings before adopting new production defaults.