# Full RNNoise 20-second backpropagation correction — 2026-11-08

**Scope:** 2,884,769-parameter (conditioning=128, GRU=384) RNNoise-topology research model with the project's **custom 8 kHz spectral features**. **Not native Xiph RNNoise and not a deployable native RNNoise checkpoint.** Home-station computer rather than Raspberry Pi is the target.

## Why we corrected it

The project had already established that low-SNR SSB speech, QSB and noise estimator settling require examining **several seconds of continuous reception**. Earlier experiments retained the GRU states over 20-second examples, but unnecessarily detached their computation graph at each **five-second** boundary. This prevented loss gradients from reaching earlier events more than five seconds before the error. Retaining the forward state alone was not equivalent to learning 20-second dependencies.

The corrected training step processes **2,000 consecutive output frames in a single differentiable forward graph**, calculates onset-aware gain/VAD loss over the entire passage and calls backward **once** before a single optimizer step. No recurrent detach or state reset occurs inside a 20-second passage. Gradients are clipped to norm 5.

## Provenance and checkpoint handling

- The existing interrupted training state was recovered locally, including **model weights, AdamW optimizer, RNG state, epoch, step and data order**. The five-second checkpoint is preserved unchanged.
- The 20-second continuation saves to a **different** file, with a `tbptt_frames=2000` field and per-update history. Compatibility checks reject resuming a 20-second run from a checkpoint with mismatched BPTT metadata without an **explicit** one-time initialization.
- A separate, fresh full-context experimental branch was also preserved for debugging and comparison; do not mix its update counts with the continued run.
- The trainer is CPU-capable; the training data is the existing 800 prepared 20.03-second examples, with 96 held-out validation examples. Full-batch loss/validation scores are **not yet** evidence of better intelligibility.
- Isolated verification includes full-vs-chunked forward equivalence, exact 2,004-frame/full-2000-output-step invocation, finite 20-second optimizer gradients, full-length loss equivalence before weight updates, and parameter count.

## Evaluation remains unchanged

**Whisper beam=2**; **eight independent held-out clips per SNR/noise/QSB cell**; the largest per-clip WER dropped for the headline 7-clip score; also retain all-eight WER and strictly paired common-exclusion WER. Evaluate −10, −5 and 0 dB with and without QSB. Never interpret improved training loss as a demonstrated improvement in human listening intelligibility.

## Important qualifications

- 20-second BPTT does not guarantee that the GRU learns to use all 20 seconds; effective recurrent memory remains an empirical question.
- The present weights are trained on a **non-native custom 8 kHz front end**. Additional work is necessary to test a fully trained **native 48 kHz Xiph RNNoise** against DPDFNet.
- Loss and WER from the earlier **retracted two-second-reset experiment** remain invalid for our central research question.
- This file documents the correction and status, not a completed WER comparison.

Upstream training architecture: https://github.com/xiph/rnnoise/blob/main/torch/rnnoise/rnnoise.py .
