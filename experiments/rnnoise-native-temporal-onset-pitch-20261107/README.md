# SSB Speech Lab — Native RNNoise temporal, onset and pitch sweep (7 November 2026)

**Goal:** Find out whether tuning pretrained RNNoise internal suppression dynamics can match or beat genuine DPDFNet-2 on noisy SSB-compatible audio, with **WER as the primary criterion**, separately for −10, −5, 0, and +5 dB and for Gaussian hiss and the supplied real recorded solar interference. **No conventional Wiener/mask/spectral suppression.** No dry-signal mix, no synthetic/imitated RNNoise network, no oracle onset.

## Implementation

- The `librn_gain_hook.so` is compiled from `rn_gain_hook.c` and interposes the `compute_rnn` gain output and `rnn_pitch_filter` of the **genuine** pretrained model bundled in the user-supplied `pyrnnoise` wheel. The RNNoise weights remain untouched.
- **Temporal:** supplemental causal release smoother `max(current_gain, rho * previous_gain)` with `rho=0.80` (the native RNNoise internal 0.6 limiter remains intact). This prevents rapid decreases; gain increases are not slowed. It is *not* a directly adjustable native attack parameter.
- **Onset protection:** after a causal noisy-audio energy rise + native RNNoise VAD rise, set a minimum neural-band gain for four 10-ms frames across roughly 300–3400 Hz. The tested floor is 0.25 or 0.40; the lower-threshold 0.45/6-frame detector was discarded because of repeated false speech triggers and insertions.
- **Pitch:** compare stock pitch weighting 1.0 against 0.5, and development-only 0.0. The hook blends the pitch-filtered and unfiltered complex FFT spectra before the neural band mask. Other RNNoise stages are unchanged.

**Critical limitation:** For exact experimental reproducibility, the causal detector's onset schedule is computed offline from an initial stock RNNoise VAD pass, then applied in a second native processing pass. Each trigger uses only past/current noisy-audio and VAD evidence—no ground-truth speech labels or look-ahead—but the two-pass runner is **not a one-pass deployable real-time implementation**. If a candidate works it must be ported to the one-pass native inference code and latency measured before integration.

## Protocol

Development speakers: `2035`, `2086` (`dev-clean`, 120–122 reference words per speaker, 5-second noise-only lead-in, then several consecutive target passages). Speaker-disjoint confirmation speakers: `2277`, `7976`, set aside **before evaluating these candidate settings**. Band-limited noisy mixtures, seeds, noise files and reference transcripts are identical for each algorithm per condition. Speech processing is continuous, followed by offline Faster-Whisper `base.en`, beam 5, temperature 0, no ASR VAD, Levenshtein word substitutions/deletions/insertions. The WAV input to each system is matched; only output changes. Background noise comfort is a secondary diagnostic, not a proxy for WER.

Frozen confirmation conditions: unprocessed, DPDFNet-2, stock RNNoise, `rho=.80`, pitch=0.5, and `rho=.80` + four-frame onset floor=0.25 + pitch=0.5. The confirmation is **small** (two speakers) and not adequate to assert population superiority, infer an optimal SNR-conditional policy, or validate generalization to live RF conditions.

## Reproduce

```bash
cc -shared -fPIC -O2 -o librn_gain_hook.so rn_gain_hook.c -ldl -lm
LD_PRELOAD=$PWD/librn_gain_hook.so python test_causal_native.py
# Run after placing the original DPDF, RNNoise and Faster-Whisper assets in the configured paths:
LD_PRELOAD=$PWD/librn_gain_hook.so python run_causal.py --speakers 2035 2086 --configs pitch05 gate025_sm80_pitch05 --output development_pitch
LD_PRELOAD=$PWD/librn_gain_hook.so python run_causal.py --speakers 2277 7976 --configs smo80 pitch05 gate025_sm80_pitch05 --baselines --output holdout
python summarize.py
```

`run_causal.py` requires `native_gain_experiment.py` for corpus generation and `rnnoise_threeway/native_core.py`, `rnnoise_threeway/rn_variants.py`, and the genuine user-supplied wheel native shared library, plus reference data and offline model. `test_causal_native.py` exercises stock identity and modified behavior separately. Results contain complete recognized transcripts and token edit counts. Scripts do not change the SSB Speech Lab live application or production presets.