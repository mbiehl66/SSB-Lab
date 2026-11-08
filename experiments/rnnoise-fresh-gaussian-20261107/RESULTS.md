# Fresh held-out Gaussian RNNoise comparison — archived result summary

**Run reported:** 7 November 2026. **Status:** completed exploratory ASR test; summary recovered from the preceding project evaluation. The per-clip hypotheses, exact seeds and runnable experiment directory were not available for this Git synchronization, so the table below has **not been independently rerun or audited** here.

## Experimental comparison

- The existing SSB-specific compact RNNoise network (95,841 parameters, trained from scratch) was evaluated against stock RNNoise and the unprocessed mixture.
- Two fresh held-out audiobook clips (~33 and ~42 seconds), together **212 reference words per SNR**, were compared with matched Gaussian-noise waveforms for all processing conditions.
- Test SNRs were −10, −5, 0 and +5 dB. No additional receiver front-end filtering was applied in this comparison.
- These are audiobook/noise mixtures, **not real received SSB communications**. WER is an ASR metric; listening intelligibility was not directly measured.

| Gaussian input SNR | Raw WER | Stock RNNoise WER | SSB-trained RNNoise WER |
| ---: | ---: | ---: | ---: |
| −10 dB | 99.5% | **89.2%** | 99.5% |
| −5 dB | 86.3% | **72.2%** | 87.7% |
| 0 dB | **38.2%** | 54.2% | 65.1% |
| +5 dB | **22.2%** | 31.1% | 36.8% |

## Interpretation and limits

The compact newly trained RNNoise did not beat the stock model at any of the four SNR values. At 0 and +5 dB, raw speech had lower WER than both neural models. With only two audiobook clips, the results are descriptive and not a basis for selecting production SNR presets.

These figures relate to a **different test set** from `experiments/rnnoise-ssb-trained-20261107/REPORT.md` and `experiments/wdsp-gaussian-20261107/REPORT.md`. They must not be pooled across those tables. Original per-clip ASR text, error components (S/D/I), and exact input hashes would be needed for a reproducible verification. No application parameters or model weights were changed.
