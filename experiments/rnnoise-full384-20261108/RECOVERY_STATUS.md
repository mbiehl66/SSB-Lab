# Full-width RNNoise training recovery — 8 Nov 2026

**Status: partial, checkpointed, reproducible restart; no updated WER scores.** The previously reported full-width epoch-1 / partial-epoch-2 checkpoint was not present in the available restored files or GitHub. This is a **fresh reconstructed training run**, not a continuation from those lost weights.

## Verified run

- Model: two-convolution / three-GRU RNNoise **topology**, conditioning 128, GRU width 384, **2,884,769 parameters**.
- **Non-native 8 kHz SSB features:** uses the custom 65-dimensional 8-kHz spectral representation in the archived stateful20 source. This checkpoint is *not* a native 48 kHz Xiph RNNoise model.
- Audio: independent 20-second Gaussian-noise/SNR training passages, repeated phonetic onsets and gaps, nominal SNR −15 to +6 dB; recurrent state persists through the entire example. Training uses **5-second truncated backpropagation through time**, detaching but not resetting hidden states between windows.
- **Epoch 1 completed:** 320 passages, batch 2, 160 updates. **Epoch 2 in progress:** training set expanded to **800** matched passages, 36 additional updates; **196 updates total**.
- 96 independent validation passages and full 800-passage matched Gaussian/no-QSB and Gaussian/QSB feature arrays were generated, with provenance from supplied Opus archives. Full-width **QSB training has not yet been run**.
- Validation loss on the same eight held-out passages: initialized model **1.78461**; 160 updates **0.36079**; 195 updates **0.33216**. This is spectral/VAD target loss, **not WER**.
- Verified architecture parameter count, full-versus-chunked recurrent state equivalence, speaker-disjoint training vs validation splits, complete 800-row feature storage, checkpoint load and optimizer-state restoration. Four isolated tests passed.
- The recovered **196-update checkpoint** includes model weights, AdamW optimizer moments, complete update history, epoch and batch cursor, RNG states and training config. SHA-256: `e10fe9a398150e13fa85919d68b5fac10275c50a4a83f4dc3df33aba4e70ce88`.

## Artifacts and continuation

The downloadable conversation artifact `SSB_RNNoise_Full384_Resume_20261108.zip` contains the **34 MB checkpoint**, compatible 5-second-TBPTT resumable trainer, source feature generator, recovery tests, checkpoint hash and reproduction instructions. GitHub does not store the checkpoint or large feature arrays, consistent with the repository's source-only policy.

On a workstation with source Opus archives, regenerate the deterministic arrays by running `stateful20.py prepare --ntrain 800 --nval 96`, then continue using the bundled `full384_resume_5s.py --resume --train-count 800 --epochs 6 --tbptt-frames 500 --max-updates 0` command. Paths in the script may need adjustment from `/mnt/data`.

The model is **not converged or validated for intelligibility**. No beam=2, eight-clip-per-bucket WER retest, human listening test, or deployment was completed for these weights. Do not make production or scientific-superiority claims on the basis of the validation-loss trajectory.

Source: [RNNoise official architecture](https://github.com/xiph/rnnoise/blob/main/torch/rnnoise/rnnoise.py).