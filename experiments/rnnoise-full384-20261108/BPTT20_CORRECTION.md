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

## Controlled 49-update continuation comparison (2026-11-08)

Both variants were initialized from **exactly the same saved model and AdamW optimizer at 196 updates**. The batch/seed, shuffled data order, 800-example corpus, network topology, loss, learning rate and continuation length were held constant; the sole intervention was **500 versus 2,000 backpropagation frames** (5 versus 20 seconds). Both reached **245 total updates**.

**Held-out 20-second spectral-gain/VAD validation loss** (the same first 16 pre-existing validation examples per arm, lower better):

| Validation condition | 5-second BPTT | 20-second BPTT | 20 s minus 5 s |
|---|---:|---:|---:|
| Without QSB | 0.345844 | 0.346296 | +0.000452 |
| With QSB | 0.348844 | 0.349267 | +0.000423 |

The first 49 full-context updates **did not produce a validation-loss advantage**; both differences are very small, and this is **not a WER comparison**. The model is still early in training relative to upstream RNNoise training guidance.

To verify that changing BPTT was a real gradient intervention rather than merely an equivalent forward pass, one deterministic held-fixed 20-second batch was evaluated using both gradient horizons at the identical **196-update checkpoint**. Forward losses agreed to within ~5×10⁻⁸, whereas selected gradient vectors changed:

| Parameter tensor | Relative L2 gradient difference (20 s vs 5 s) | Cosine similarity |
|---|---:|---:|
| First convolution weights | 30.33% | 0.9575 |
| First GRU input weights | 25.14% | 0.9691 |
| Second GRU input weights | 28.36% | 0.9618 |
| Third GRU input weights | 16.32% | 0.9873 |
| Output gain-head weights | <0.001% | ≈1.0000 |

These measurements establish that gradient truncation **materially changed the optimization signal in recurrent layers**, despite nearly identical immediate validation loss. They do not imply better word recognition or human intelligibility.

**Verification:** five dedicated BPTT unit tests passed, including finite 20-second gradient update, exactly one 2,004-frame network call, full-vs-overlapped forward equivalence and model width. Paired-validation records and per-parameter gradients are in the conversation research package. The untrimmed and per-processor trimmed WER evaluation remains outstanding; future experiments must use the established beam-2, eight-clips-per-bucket reporting standard.

## Further 20-second training to 320 total updates

The corrected model continued from its 245-update checkpoint to **320 total updates**. This represents **124 full-context BPTT updates since the explicit transition from the common 196-update 5-second checkpoint**. Its full model+optimizer+RNG checkpoint is preserved in the downloadable experiment package.

The same **16 fixed held-out 20-second validation passages per arm** were scored for every checkpoint (feature-target loss, not WER):

| Checkpoint | Total updates | BPTT used in subsequent training | No-QSB validation loss | QSB validation loss |
|---|---:|---|---:|---:|
| Common original | 196 | 5 s | 0.355146 | 0.358161 |
| Matched five-second continuation | 245 | 5 s | 0.345844 | 0.348844 |
| Matched 20-second continuation | 245 | 20 s | 0.346296 | 0.349267 |
| Further 20-second continuation | **320** | 20 s | **0.344981** | **0.349928** |

Compared with its own 245-update checkpoint, the 320-update network improved non-fading validation loss by about **0.00132**, while fading validation loss **increased by about 0.00066**. The continuation is therefore **not evidence of a consistent QSB or intelligibility benefit**.

**Training artifact status:** The complete download contains 4 checkpoints (common original, matched 5 s at 245, matched 20 s at 245, 20 s at 320), scripts, manifests, five passing unit tests, gradient diagnostics and paired validation records, but not the ~1.4 GB training feature arrays or licensed user audio source archives. Exact file SHA-256 hashes are in its bundle manifest.

**No corrected beam=2, eight-independent-clip-per-SNR/QSB-bucket WER evaluation has been run on these 320-update weights.** Training is still incomplete relative to upstream scale; do not deploy on the basis of feature-validation loss.
