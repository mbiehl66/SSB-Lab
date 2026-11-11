# DPDFNet fine-tuning for SSB — design and baselines

Goal: improve DPDFNet's word-recovery on SSB speech against the agreed operating
profile, and accept a checkpoint only if it beats the frozen baseline on held-out
speakers with no regression at -5 or 0 dB.

## Metric

- WRR = (N - S - D)/N, DR = D/N, measured by the existing Whisper harness
  (`experiments/ssb-speaker-disjoint/run_eval.py`), pooled per condition and SNR.
- Weighted WRR over five SNRs: **-10 dB 5 %, -5 dB 35 %, 0 dB 35 %, +5 dB 20 %,
  +10 dB 5 %**. A condition must be measured at all five SNRs to be scored
  (`score_wrr.py` reports `n/a` otherwise).

## Candidate models

| model | params | MACs | inference RTF (M4, ONNX CPU) |
|---|---|---|---|
| dpdfnet2_8khz | 2.51 M | 1.29 G | 0.081 (12.3x realtime) |
| dpdfnet8_8khz | 3.56 M | 3.99 G | 0.216 (4.6x realtime) |

DPDFNet-2 is 3.1x cheaper per MAC and 2.7x faster end to end. For a fine-tune on
~110 h of LibriSpeech it is the more defensible target: less capacity to memorise
the corpus, and a 1000-3000 step budget goes 2-3x further.


## Frozen baselines (7 speakers x 3 seeds, identical protocol)

| SNR | DPDFNet-2 WRR / DR | DPDFNet-8 WRR / DR |
|---|---|---|
| -10 | 12.0 / 12.1 | 15.6 / 10.5 |
| -5 | 30.9 / 3.8 | 41.6 / 3.2 |
| 0 | 60.5 / 2.1 | 63.7 / 4.9 |
| +5 | 76.8 / 1.9 | 80.5 / 1.2 |
| +10 | 88.2 / 0.9 | 88.8 / 0.9 |
| **weighted** | **52.4** | **58.2** |

The gap is concentrated at -5 dB (10.7 pp), which carries 35 % of the weight.
DPDFNet-2 deletes *less* at 0 dB (DR 2.1 vs 4.9) but recovers fewer words overall.
Any fine-tune of the 2 must close 5.8 pp to beat the frozen 8; a fine-tune of the 8
only has to beat 58.2 outright.

Reproduce: `score_wrr.py <results.csv> --seeds 3 --per-snr`

## Baseline protocol

Seven speakers (5 development + 2 confirmation), 3 noise seeds, five SNRs, beam 2,
identical mixture generation. Baselines are scored with the same harness the
fine-tune will be judged on.

## Prerequisites not yet in place

- Upstream repo (ceva-ip/DPDFNet) ships PyTorch model definitions and `.pth`
  checkpoints but **no training loop, loss, or data pipeline** — those must be built.
- No `torch` in the app venv; numpy 2.5.4 currently breaks numba, so the offline
  `dpdfnet.enhance()` path is unavailable (streaming inference is unaffected).
- Data on disk: LibriSpeech train-clean-100 (~100 h), dev/test-clean (~11 h).
  Noise is synthetic Gaussian at present; real receiver noise is the gap.



## 16 kHz pretrained baseline (the fine-tune's true reference)

| SNR | 16 kHz WRR / DR | 8 kHz WRR / DR |
|---|---|---|
| -10 | 13.1 / 16.0 | 15.6 / 10.5 |
| -5 | 38.1 / 4.5 | 41.6 / 3.2 |
| 0 | 61.3 / 2.7 | 63.7 / 4.9 |
| +5 | 78.3 / 1.7 | 80.5 / 1.2 |
| +10 | 87.7 / 0.8 | 88.8 / 0.9 |
| **weighted** | **55.5** | **58.2** |

The 16 kHz model starts 2.7 pp behind the shipped 8 kHz model, uniformly across
SNRs and worst at -5 dB: SSB energy sits in the bottom quarter of a 16 kHz
spectrum. Two acceptance lines therefore apply: beat 55.5 to prove the fine-tune
helped, beat 58.2 to justify shipping it over the current 8 kHz model.

Reproduce: `score_wrr.py .../ckpt0_a .../ckpt0_b --seeds 3 --per-snr`

## Fine-tuning setup (built)

- `train.py` — LibriSpeech train-clean-100 (native 16 kHz) -> 300-3100 Hz bandpass ->
  band-limited Gaussian noise at SNRs sampled 5/35/35/20/5 -> DPDFNet-8 (3.548 M,
  `model/dpdfnet.py`, waveform in/out). Loss 0.5*SI-SDR + 0.5*multi-resolution
  spectral. AdamW 3e-5, cosine, grad clip 1.0, CPU only (MPS cannot back-propagate
  the model's unfold op). Checkpoints every 250 steps; `--init`/`--step-offset`
  support resuming.
- Eval engine `dpdfnet8_16k:step=N` in `run_eval.py` (step 0 = pretrained), resampling
  8k->16k->8k so it scores on the existing mixtures.
- `eval_ckpt.sh <step>` runs five per-SNR shards in parallel with distinct output
  names (the harness names result files per engine only, so parallel SNR shards
  would otherwise overwrite each other) and prints weighted WRR.

Measured on this laptop: CPU training step 2.0 s at B=8 x 1 s, ~5 s at B=8 x 2 s;
inference RTF of the 16 kHz PyTorch model 0.096-0.174.



## First fine-tune result: step 250 (250 steps, 2 s windows, B=8, lr 3e-5)

| SNR | pretrained 16 kHz | step 250 | delta | DR pretrained -> tuned |
|---|---|---|---|---|
| -10 | 13.1 | 18.3 | **+5.2** | 16.0 -> 2.3 |
| -5 | 38.1 | 43.1 | **+5.0** | 4.5 -> 1.9 |
| 0 | 61.3 | 65.4 | **+4.1** | 2.7 -> 2.0 |
| +5 | 78.3 | 81.2 | **+2.9** | 1.7 -> 1.3 |
| +10 | 87.7 | 89.4 | **+1.7** | 0.8 -> 1.2 |
| **weighted** | **55.5** | **59.6** | **+4.1** | |

Both thresholds cleared: 55.5 (fine-tune helped) and 58.2 (the shipped 8 kHz
model). The gain is positive for all seven speakers (+1.2 to +5.3 pp) and at every
SNR, and the deletion rate at -10 dB collapses from 16.0 % to 2.3 %.

Validity checks: no speaker overlap between train-clean-100 and the seven
evaluation speakers (verified by directory scan). Only 250 optimiser steps were
taken; the 4 s-segment continuation starts from this checkpoint.

Caveat: whole-clip evaluation (one forward pass per clip). The streaming test is
still required before this counts as a deployment candidate.



## Streaming regime (deployment-faithful)

The 8 kHz baseline (58.2) was always measured through `dpdf_process` ->
`StreamEnhancer`, i.e. streaming. The 16 kHz numbers above are whole-clip forwards.
Exporting each checkpoint to ONNX and running it through the same streaming path
gives the like-for-like comparison:

| SNR | 16 kHz pretrained (stream) | 16 kHz step 250 (stream) | delta |
|---|---|---|---|
| -10 | 12.1 | 18.3 | +6.2 |
| -5 | 37.8 | 41.1 | +3.3 |
| 0 | 59.7 | 63.0 | +3.3 |
| +5 | 77.7 | 79.9 | +2.2 |
| +10 | 85.9 | 89.0 | +3.1 |
| **weighted** | **54.6** | **57.8** | **+3.2** |

Whole-clip interpolation for the same checkpoint was 59.6, so whole-clip flatters
this model by ~1.8 pp and must not be compared with the 8 kHz streaming figure.

**Standing after step 250:** the fine-tune buys +3.2 pp in the deployment regime and
closes most of the wideband penalty (2.7 pp deficit -> 0.4 pp), but the shipped
8 kHz model remains 0.4 pp ahead through the identical streaming path.


## Final result (streaming regime, weighted WRR)

| model | weighted WRR | vs 8 kHz deployed |
|---|---|---|
| 8 kHz DPDFNet-8 (deployed) | 58.2 | - |
| 16 kHz pretrained | 54.6 | -3.6 |
| 16 kHz + 250 steps (2 s windows) | 57.8 | -0.4 |
| **16 kHz + 1000 steps (250 at 2 s, 750 at 4 s)** | **58.5** | **+0.3** |

Per SNR for the final checkpoint (streaming):

| SNR | 16 kHz tuned | 8 kHz deployed | delta |
|---|---|---|---|
| -10 | 19.1 | 15.6 | +3.5 |
| -5 | 40.5 | 41.6 | -1.1 |
| 0 | 64.9 | 63.7 | +1.2 |
| +5 | 80.8 | 80.5 | +0.3 |
| +10 | 89.5 | 88.8 | +0.7 |

The fine-tune gains **+3.9 pp** over its own pretrained base in the deployment
regime, and the gain grew with training (57.8 -> 58.5 for steps 250 -> 1000), even
though the whole-clip numbers were flat between 250 and 750.

**Verdict: do not ship.** +0.3 pp over the incumbent is inside the measurement noise
of this harness, and it would cost +10 % MACs plus a second model file. The result
that matters is the method: fine-tuning a matching checkpoint on SSB mixtures buys
~4 pp, and the same recipe applied to the 8 kHz model (whose training-graph
configuration has to be reverse-engineered first) would start from 58.2 instead of
54.6.


## 8 kHz fine-tuning via BPTT (streaming graph)

The released 8 kHz checkpoint only matches the streaming architecture (see above), so
it is fine-tuned in that graph: per-frame spectra, RNN state threaded, spectral loss
on the enhanced magnitude, first 0.5 s masked (cold-start warm-up).

- `train_stream8k.py` — LibriSpeech -> 8 kHz SSB bandpass -> Gaussian noise at the
  weighted SNRs -> Vorbis STFT (win 160, hop 80) -> frame-by-frame forward ->
  log-magnitude + spectral-convergence loss on frames after the warm-up mask.
- Front-end parity with deployment: correlation **0.99999** at a constant
  -320-sample (-40 ms) lag, caused by overlap-add latency, not signal content.
- Cost: ~0.097 audio-s per wall-s, i.e. ~46 s per 4 s example, because BPTT runs
  ~400 sequential GRU steps at batch size 1. 500 steps ~= 5 h; the 16 kHz
  whole-sequence trainer did 1000 steps in 73 min.
- `export_ckpt8k.py` — checkpoint -> ONNX with the required metadata
  (`state_size`, window/norm), which `StreamEnhancer` needs.
- Harness engine `dpdfnet8_ft8k:step=N` evaluates an exported checkpoint through
  the same streaming path the app uses.

### Save-path bug (fixed 2026-11-10)

The first 250-step run saved `correct_state_dict(model.state_dict())`; the model is
already the streaming graph, so the conversion was applied twice. Ten GRU tensors
collapsed pairwise (`weight_ih` and `weight_hh` mapped to one key), so every saved
checkpoint was missing half of those tensors and could not load. Three hours of
training were lost. Fixed by saving the raw streaming state dict (851 keys,
strict round-trip verified) and re-running.

Baseline for this run: 8 kHz streaming weighted WRR **58.2** (re-measured, matches
the deployed number exactly).

### 50-step screens and the probe-window correction (2026-11-10)

Three 50-step screens were run from the base 8 kHz streaming checkpoint:

| Screen | Loss | LR |
|---|---|---|
| A (`step=9001`) | linear | 1e-5 |
| B (`step=9002`) | linear | 3e-5 |
| C (`step=9003`) | log-magnitude L1 | 1e-5 |

The first comparison of these screens against the 62.2 base was **invalid**: the
base was measured with `--max-seconds 3` (scored 5/32/37 words per clip, 222
reference words per SNR across three seeds), while the screens were measured on the
full scored passages (110/147/240 words per clip, 1491 per SNR). Window length
alone moves the unprocessed score by 5 pp (49.9 -> 44.9), so the two runs cannot be
subtracted. The base and screen B were re-run on full passages with identical
settings; all three screens' full-passage numbers are directly comparable to that
base. Per-seed weighted spread on this probe is 1.5-4.4 pp, so differences below
~2 pp are not separable from noise.

Probe: the same three LibriSpeech clips, five SNRs, three seeds, beam 2, `base.en`,
synthetic Gaussian noise.

| run | -10 | -5 | 0 | +5 | +10 | weighted WRR |
|---|---|---|---|---|---|---|
| unprocessed | 7.0 | 16.1 | 54.5 | 77.3 | 87.1 | 44.9 |
| base (`step=0`) | 13.3 | 45.5 | 66.5 | 81.6 | 88.7 | 60.6 |
| A (`step=9001`) | 16.1 | 43.9 | 68.9 | 81.6 | 88.3 | 61.0 |
| B (`step=9002`) | 17.8 | 44.2 | 69.3 | 81.4 | 87.9 | 61.3 |
| C (`step=9003`) | 14.4 | 42.3 | 70.3 | 80.3 | 87.9 | 60.6 |

Mixtures are bit-identical to the earlier screen runs (SHA-256 equal on all 45
unprocessed rows).

**Corrected verdict on the screens.** On full passages the base scores 60.6, not
62.2, and A/B/C land at 61.0/61.3/60.6 (+0.4/+0.7/0.0 pp). The base's own
seed-to-seed spread is 4.4 pp (57.6-62.0), larger than every screen delta, so no
screen is separable from base in either direction. The mechanism is consistent
though: at -10 dB the screens cut deletions (DR 13.0 -> 3.2-4.3 %) and pay for it
with substitutions and insertions; at +5/+10 dB they lose ~1 pp. The earlier
3-second-window probes (steps 25-300, including the 62.2 figure) are internally
consistent but use a different scale and cannot resolve deltas of this size.

### Real-radio-noise probe

`run_eval.py --noise-file <wav>` replaces the synthetic Gaussian noise with a real
recording: the file is bandpassed (300-3100 Hz), a deterministic random window is
drawn per seed from the recording, and the window is RMS-calibrated to the scored
interval exactly like the Gaussian mixtures. The Gaussian path is unchanged
(verified byte-identical mixture hashes against `base3`).

Source: `data/radio_real/noise_only/radio_static.wav`, 15:00, 8 kHz mono, from a
real receiver. It is speech-free (VAD finds no segments anywhere in the 15 min) and
already band-limited (99.8 % of energy in 300-3100 Hz), but it is coloured rather
than flat: spectral flatness 0.40 vs 0.995 for bandpassed Gaussian, and only 11.1 %
of energy above 2.4 kHz vs 23.6 % for Gaussian.

Probe: the same three LibriSpeech clips, five SNRs, three seeds, beam 2, `base.en`,
with the real static in place of Gaussian.

| run | -10 | -5 | 0 | +5 | +10 | weighted WRR | weighted WER* |
|---|---|---|---|---|---|---|---|
| unprocessed | 12.6 | 46.3 | 77.7 | 86.8 | 90.7 | 65.9 | 43.7 |
| base (`step=0`) | 54.4 | 74.2 | 82.6 | 88.7 | 92.8 | 80.0 | 23.2 |
| B (`step=9002`) | 55.8 | 75.3 | 82.3 | 88.7 | 92.8 | 80.3 | 23.5 |

\* insertion-inclusive, same five-SNR weights; WRR itself counts S+D only.

**Same nominal SNR is not the same difficulty.** At -5 dB on clip 1221, STOI is
0.652 with the real static vs 0.531 with Gaussian, and the enhancer reaches 0.871
vs 0.740. The static is strongly coloured and rolls off above 2.4 kHz, so at
matched in-band RMS it masks less than flat Gaussian noise. The real-static curve
is an absolute check on a real receiver recording, not a drop-in replacement for
the Gaussian SNR grid; do not read the two weighted numbers as the same scale.

Base and B are again indistinguishable: B is +0.3 pp in weighted WRR (consistent
across seeds, which barely vary here because the static is stationary), while its
insertion-inclusive WER is no better (23.5 vs 23.2) and it inserts substantially
more at -10 dB (WER 69.5 vs 55.1; WRR ignores insertions). No screen checkpoint is
a deployment candidate on real noise either.

Reproduce:

```
.venvs/ssb-train/bin/python experiments/ssb-speaker-disjoint/run_eval.py \
  --eval smoke --clips test_121_121726_0000 test_1221_135767_0001 test_1284_134647_0000 \
  --snrs -10 -5 0 5 10 --engines unprocessed dpdfnet8_ft8k:step=0 \
  --seeds 3 --jobs 4 --noise-file data/radio_real/noise_only/radio_static.wav \
  --out-name probe3_real_static
```

### Additional real-noise sources (2026-11-10 upload)

The follow-up upload added 40 m UK/French and 80 m German QSO recordings plus a
24.3-minute 2017 websdr "Dual Receivers" capture and a 48 kHz ambient recording.

| source | duration | in-band character | VAD speech |
|---|---|---|---|
| `radio_static.wav` | 15:00 | flatness 0.40; 11.1 % of energy at 2.4-3.1 kHz | 0 s |
| `dual_rx_2017.wav` (from the websdr capture) | 21.0 min | flatness 0.46 | 0 s |
| `wideband_20261110.wav` | 2:05 | 26.1 % below 300 Hz, 7.8 % at 3.1-4 kHz; in-band flatness 0.62; 26.3 % at 2.4-3.1 kHz | 0 s |

Mining pauses from the QSO recordings does **not** yield clean noise: the other
station fills the gaps. Extracted beds measured 4.2 s of speech in 11.8 s (UK 40 m),
21.7 s in 119.9 s (French 40 m) and 13.4 s in 30.5 s (German 80 m), so they were
discarded. Only the Dual Receivers capture is mostly idle channel.

Transcripts for the new speech clips were generated with the multilingual `small`
model and are **drafts, not ground truth**: the UK 40 m draft is coherent, but the
French and Dual RX drafts collapse into repetition loops on noise. The uploaded
80 m German file is byte-identical to the existing `HAm_German_80m` clip.

All four sources, base checkpoint (`step=0`) per SNR, unprocessed weighted for
scale:

| noise source | -10 | -5 | 0 | +5 | +10 | weighted WRR | unproc. weighted | base WER* |
|---|---|---|---|---|---|---|---|---|
| SSB static | 54.4 | 74.2 | 82.6 | 88.7 | 92.8 | 80.0 | 65.9 | 23.2 |
| Dual RX 2017 | 38.1 | 65.6 | 81.8 | 87.8 | 92.1 | 75.7 | 52.3 | 34.1 |
| wideband 48 kHz | 17.2 | 46.1 | 73.4 | 85.7 | 90.5 | 64.4 | 44.0 | 41.9 |
| Gaussian reference | 13.3 | 45.5 | 66.5 | 81.6 | 88.7 | 60.6 | 44.9 | 46.1 |

\* insertion-inclusive, same weights.

The ordering matches the measured difficulty at -5 dB (STOI noisy/enhanced):
SSB static 0.652/0.871, Dual RX 0.620/0.853, wideband 0.501/0.770, Gaussian
0.531/0.740. The wideband recording is as hard as Gaussian; the two SSB-channel
recordings are easier. Base gains over unprocessed are +14.1/+23.4/+20.4 pp
(static/Dual RX/wideband). Per-seed spread on the weighted score is 0.1/0.5/1.2 pp
for those sources vs 4.8 pp for Gaussian, because the real beds are stationary.

Reproduce any row by pointing `--noise-file` at the corresponding file.

### Validated German QSO (real speech, ground-truth transcript)

The German 80 m recording now has a human-validated transcript (626 words).
Decoded with Faster-Whisper `small`, language `de`, beam 5, VAD on:

| processing | WER % | WRR % | notes |
|---|---|---|---|
| unprocessed | 40.9 | 63.6 | baseline |
| DPDFNet-8, 100 % | 56.1 | 47.9 | deletes 415 words |
| DPDFNet-8, 100 %, level-matched | 49.7 | 54.3 | level is not the cause |
| DPDFNet-8, 95 % wet (app default) | 35.6 | 71.3 | +7.7 pp over unprocessed |
| DPDFNet-8, 90 % wet | 35.0 | 71.4 | |
| DPDFNet-8, 85 % wet | 35.1 | 73.6 | within one-clip noise of 95 % |

The wet blend is not cosmetic: 100 % neural over-suppresses and loses words on
real German SSB, while the app's 95 % default improves WRR by 7.7 pp over
unprocessed. The 85-95 % range is statistically flat on this clip; keep 95 %
because it was selected on the speaker-disjoint English set and one clip is not
enough to retune.

RNNoise on the same clip: 100 % mix WER 86.1 / WRR 14.4 (415 deletions), 90 %
mix WER 43.9 / WRR 62.8 (no better than unprocessed). It is disabled in the
engine selector for this reason.

### Longer-clip test: 8 s windows, 16 kHz (2026-11-11)

Continued from the 4 s step-1000 checkpoint with 8 s windows, B=8, lr 1e-5,
checkpoint saved at step 1050. Whole-clip evaluation on the 3-clip, 5-SNR,
3-seed probe:

| run | -10 | -5 | 0 | +5 | +10 | weighted WRR |
|---|---|---|---|---|---|---|
| step 1000 (2 s + 4 s) | 19.0 | 47.4 | 68.0 | 80.6 | 88.4 | **61.9** |
| step 1050 (50 steps at 8 s) | 18.5 | 46.6 | 67.7 | 80.3 | 88.7 | **61.4** |

8 s is **-0.5 pp**, inside seed noise and not an improvement. The run was stopped
after the 50-step check rather than spending another 45 min on steps 51-100, and
the 8 kHz 8 s run was not started. Loss fell from -4.27 to -3.39 over the 50
steps but did not translate into WRR.

### 8 kHz fine-tune verdict (2026-11-10)

- 50-step screens A/B/C are statistically indistinguishable from the base on
  full passages (60.6 vs 61.0/61.3/60.6 weighted WRR), and the base's own seed
  spread is 4.4 pp. The 3-second-window probes at 25-300 steps were equally flat.
- Real radio static is a much easier condition than matched-RMS Gaussian, and
  there B gains +0.3 pp WRR but loses on insertion-inclusive WER (23.5 vs 23.2).
- No 8 kHz fine-tuned checkpoint beats the deployed model by a margin that
  survives measurement noise. Keep the shipped `dpdfnet8_8khz`; do not promote a
  screen or spend more compute on this objective without a different data/loss
  design.
- The German QSO is the first real speech recording with a verified transcript:
  it supports the 95 % blend (+7.7 pp WRR over unprocessed) and rejects 100 %
  neural, but one clip is not a domain verdict.

## Deployment path, if it holds up

1. Export the chosen checkpoint to ONNX (`onnx_model/export_dpdfnet_to_onnx.py`,
   parity-validated by the script itself).
2. In the app, `neural_stream.py` selects `dpdfnet.StreamEnhancer(model='dpdfnet8_8khz')`.
   The 16 kHz equivalent is `StreamEnhancer(model='dpdfnet8', onnx_path=<exported>)`;
   the 48 kHz graph, filters, blanker and conventional chain are untouched, and the
   model's algorithmic latency stays ~40 ms.
3. Budget: +10 % MACs (4.37 G vs 3.99 G) and 2.7-3x slower inference in PyTorch-CPU,
   but ONNX runtime is the deployment path and has not been profiled at 16 kHz yet.
4. Do not ship without the streaming WRR number: whole-clip eval is the easier regime.

## Streaming acceptance test (planned)

Whole-clip evaluation runs one forward pass per clip; the app streams with carried
state. To test the deployment regime:

1. Export the fine-tuned 16 kHz checkpoint to ONNX with the upstream exporter
   (`onnx_model/export_dpdfnet_to_onnx.py --checkpoint <pth>`), which loads the
   training-format state dict through `correct_state_dict`.
2. Evaluate that ONNX file through `dpdf_process(..., model_path=...)`, i.e. the
   same `StreamEnhancer` path the app uses, feeding 10 ms hops with state carried.
3. Score with `score_wrr.py` and compare against the whole-clip number.

A gain must survive streaming to count as a deployment candidate. Note the
regime difference: training uses zero initial state per 4 s window, whole-clip
eval uses one state for 60-80 s, streaming uses state across the whole clip too
but advances frame by frame.

## Plan

1. Separate training venv (torch + MPS), leaving the app venv untouched.
2. Time 20 real training steps to replace the 30-100 s/step estimate with a number.
3. Build the mixture pipeline: SSB bandpass, five SNRs, weighted sampler.
4. Train with a differentiable objective (multi-resolution spectral + SI-SDR);
   WRR is non-differentiable and is reserved for acceptance.
5. Freeze the encoder, train a small adapter, then evaluate with `score_wrr.py`.
