# DPDFNet-8 long-context CPU pilot — 2026-11-09

**Status:** one verified optimizer update, not WRR-evaluated or selected.

- **Objective weights:** −10/−5/0/+5/+10 dB = **5% / 35% / 35% / 20% / 5%** for validation WRR, and the same probabilities for the five training-SNR anchor buckets. The training SNR additionally jitters ±2 dB.
- **Training network:** recovered CEVA DPDFNet-8 8-kHz streaming model. Stock/recovered initial weights are immutable; DPDFNet-2 and continuity model 05 are not trained by this experiment.
- **Episode:** 30.00 seconds of audio, 3,001 10-ms STFT frames. State initialized **once** for the episode and passed forward without reset.
- **Gradient horizon:** first 2,801 frames (about 28 seconds) were no-gradient context; the final 200 frames (2 seconds) backpropagated in two 1-second TBPTT chunks; optimizer called **once**. This is not 30-second BPTT.
- **Actual observation:** training SNR **−5.6849888 dB**, speaker **6367**, training loss **0.0018007851**, gradient norm **0.0046070903**, elapsed CPU update **83.63 s**.
- **Checkpoint validation:** the saved checkpoint (`runs/long8_30s_wrr53535205_pilot/last.pt`) reports step=1 and embeds both sampling and selection weights as `{'-10':0.05,'-5':0.35,'0':0.35,'5':0.2,'10':0.05}`. A checkpoint from the previous weighting cannot be resumed under the changed run configuration.
- **Code checks:** `pytest tests/test_long_sequence.py -q` → **6 passed**. The complete recovered-pipeline suite was not collected: `onnxruntime` is missing in this runtime.
- **What cannot be claimed:** no WRR, WER, ASR insertion change, comparative effect, or robust generalization was measured for this checkpoint. The 40-case speaker-disjoint validation remains outstanding.

The pilot is deliberately separate from earlier 240-ms runs. Full-passage BPTT and real-world radio testing are separate validation gates. This is a computational and correctness smoke test, not a basis for deployment.
