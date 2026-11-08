# Occasional QSB for the expanded SSB RNNoise training experiment

**Status: implementation and isolated unit tests complete; expanded neural training and WER evaluation not run.**

The historical 2026-11-07 training run used 160 20-second RNNoise feature sequences. This augmentation does **not** by itself establish an improvement at SNR <= 0 dB. It is a controlled training variable for the larger, speaker-disjoint experiment.

## Design

`qsb_fading.h` augments the native `dump_features_ssb.c` feature generator. QSB is applied **only to the desired clean-speech waveform**, after the nominal mixture-SNR gains are determined but before combining the signal with independently generated radio-band Gaussian/real noise. Both clean RNNoise target and mixture therefore include the **same** fading speech; interference remains unchanged. Ground-truth VAD labels are derived before fading, avoiding relabeling weak speech as silence just because it fades.

Defaults preserve prior results: `SSB_QSB_PROB=0` is the default (no augmentation). For the proposed run, use `SSB_QSB_PROB=0.35`: approximately 35% of the 20-second feature sequences contain 1–3 non-overlapping smooth fades, with raised-cosine onset/recovery, event duration ~1.3–4.9 seconds, usually 3–14 dB deep and rarely 14–20 dB deep. Fades are drawn from an independent deterministic pseudo-random stream derived from the feature-sequence index. Consequently changing only the QSB flag does **not** change noise generation, speech excerpts, initial nominal SNR draws or other training-sample RNG choices.

These fade durations/depths are **provisional experimental settings**, not an empirically calibrated distribution for any specific HF path. Smooth whole-band signal-level QSB is modeled here; frequency-selective fading and multipath distortion are **not** modeled.

## Training comparison

Generate equal-sized data for paired comparisons:

```bash
# Same source speech/noise/seed, different QSB treatment.
SSB_QSB_PROB=0    ./dump_features_ssb train_speech.pcm noise.pcm fg_noise.pcm train_features_nofade.f32 10000
SSB_QSB_PROB=0.35 ./dump_features_ssb train_speech.pcm noise.pcm fg_noise.pcm train_features_qsb.f32 10000
```

Here the command illustrates the native generator arguments; the real executable path, build flags, source PCM paths, and naming should match the original training instructions. Do **not** reuse the test speakers for training, select hyperparameters using test WER, or compare unequal-sized training corpora as evidence for a QSB effect. A 10,000-sequence `.f32` file occupies ~7.84 GB, and sourcing many more distinct speech utterances is preferable to recycling the earlier 33 minutes.

Prespecified experiment comparisons:

1. Larger training-data scaling, no QSB, at 1,000, 5,000, and 10,000 sequences (when computationally feasible), versus the original 160-sequence pilot; do not imply statistical confidence from repeatedly using the same voices.
2. Matched 10,000-sequence QSB and no-QSB variants, identical architecture/optimizer/early-stopping criteria and speech/noise realization.
3. Speaker-disjoint WER by **nominal** -15, -10, -5, 0, +5 dB, separately **with and without** held-out fading patterns and held-out Gaussian seeds. Report substitutions, deletions, insertions and ASR decoding sensitivity (beam 1 and 5). Use DPDFNet-2 and unprocessed audio as baselines. Calculate the fade-induced **instantaneous** SNR using the signal/noise envelope; nominal SNR alone hides deep fades.
4. Evaluate both QSB-free and QSB-affected performance. Flag a trade-off if QSB training improves fading clips but damages speech without fades, onset clarity, or consonants.

Unit tests: `python test_qsb_fading.py` compiles and exercises the C augmentation independently. It checks deterministic seeds, disabled-mode identity, bounded smooth fades, speech/noise separation and event frequency. Full RNNoise feature-generation / export / ASR integration requires the upstream RNNoise source and the previous custom build environment, neither contained in the uploaded clean app snapshot.
