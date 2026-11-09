# DPDFNet-8 30–60 second stateful training: revised SNR/WRR objective

**Research status:** pilot, not WRR-selected, not integrated in the live application. DPDFNet-2 and continuity model 05 are preserved unchanged.

## Prespecified SNR weights (2026-11-09 revision)

| SNR (dB) | WRR selection weight | Probability of synthetic training SNR anchor |
| ---: | ---: | ---: |
| −10 | 5% | 5% |
| −5 | 35% | 35% |
| 0 | 35% | 35% |
| +5 | 20% | 20% |
| +10 | 5% | 5% |

The training SNR is drawn as an anchor plus independent uniform jitter of ±2 dB. The empirical proportion of all noisy training windows in an epoch will vary because of this stochastic sampling. The training loss is an acoustic differentiable surrogate; it is **not a direct WRR gradient**. Final checkpoint selection must use the **full 40-case (eight-speaker × five-SNR) validation WRR**, with WER, S/D/I, and per-SNR results reported separately. Do not select on a single speaker or the final independent evaluation set.

**Suppression ceiling is distinct from WRR weight**: the existing post-model maximum-attenuation caps remain 15 dB at −10/−5, 20 dB at 0, and 30 dB at +5/+10 (the −10/+10 settings remain provisional). A cap is an experimental post-model STFT magnitude floor, not an inherent trained-model constraint or dry-signal blend.

## Long-context training method

`train_long8.py` and `long_mixtures.py` run DPDFNet-8 with 30–60 seconds of continuous single-speaker/noise-mixed input per optimizer update, with the streaming recurrent state propagated across all frame/TBPTT boundaries. The GPU-oriented mode accumulates gradients across the full clip. The CPU memory-limited mode first processes the long context without gradients and then backpropagates through the final **2 seconds**, using 1-second TBPTT windows. Both preserve recurrent *state* through the full input, but the CPU method does **not** learn from the first 28 seconds of a 30-second example; it learns only from the final 2 seconds conditioned on that context. Do not describe this as 30-second BPTT.

The SNR sampling distribution and WRR selection weights are part of the checkpoint provenance configuration. Resuming a checkpoint generated with the prior 10/32.5/32.5/20/5 weighting is deliberately refused; that requires a new experiment. Earlier pilot results are never relabeled as belonging to the revised regimen.

```bash
# Research CPU validation run: one real optimizer update on 30 seconds of audio
python train_long8.py --pretrained models/recovered8.pt \
  --manifest data/manifest.json --output runs/long8_weighted_cpu \
  --steps 1 --clip-seconds 30 --tbptt-seconds 1 \
  --grad-tail-seconds 2 --threads 1 --lr 0.000003

# Long-sequence training on adequate compute: all 30 seconds contribute
# gradients in TBPTT chunks (state is detached but never reset at chunks).
python train_long8.py --pretrained models/recovered8.pt \
  --manifest data/manifest.json --output runs/long8_weighted_full \
  --steps 500 --clip-seconds 30 --tbptt-seconds 1 \
  --threads 4 --lr 0.000003
```

The current CPU pilot uses much more computation per step than the previous 240-ms experiments. A single successful step establishes trainability only; no improved WRR should be inferred from it. Require stability checks, checkpoint preservation, and complete held-out WRR evaluation before designating a new model. Do not mix the pilot with prior 24-frame checkpoints.

## Implementation checks

`python -m pytest -q tests/test_long_sequence.py` returned **6 passed** after the weight change. The broader `tests/` suite could not collect in this runtime because `onnxruntime` is not installed; this is a missing dependency, not evidence that all broader tests passed.