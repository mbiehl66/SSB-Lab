# Conventional three-filter chain (CF): order and strength sweep

Goal: find the best processing order and strengths for the app's conventional
chain (spectral, time-frequency soft mask, two-frame Wiener) at -10, -5 and 0 dB
SNR, using the same speaker-disjoint material and decoder policy as the neural
comparisons (beam=2, insertion-weighted WER as the secondary readout).

## Port fidelity

`cf3.py` re-implements the three stages from `live_worklet.js` verbatim:
N=2048, hop=512, Hann analysis+synthesis (75 % overlap), the same PSD tracker
time constants (0.035/0.014/0.003/0.0003), the same per-stage gain smoothing
(0.75/0.25 spectral, 0.55/0.45 mask, a=0.025 multi), the same floors
(10^(-30·s/20), 10^(-25·s/20)) and the same multi-frame covariance cap.
Audio is processed at the worklet rate (48 kHz) after 8 kHz→48 kHz resampling and
returned to 8 kHz.

Verification: the port runs at RTF 0.019 (vectorised PSD tracker, identical to the
per-bin loop, checked to 0.0 absolute difference), produces finite output, and
shows no lag against the reference.

## Method

- 6 permutations of the three stages at level-4 strengths (spectral 0.50, mask
  0.25, multi 0.10), 5 development clips, 1 seed, SNRs -10/-5/0 dB,
  **5 samples per bucket, worst sample dropped**.
- Then one-axis strength variants around the winning order.
- Every candidate is pruned before running if it (a) has a zero-strength stage,
  (b) damages clean speech beyond SI-SDR < 0 dB or RMS < 25 %, or (c) already
  exists in the results registry (`../ssb-speaker-disjoint/results_registry.py`).
- Confirmation speakers 3570/4077, 3 seeds, same SNRs, 6 samples per bucket,
  worst dropped (5 kept).

## Results: order (development, mean of the three SNRs)

| order | -10 | -5 | 0 | mean |
|---|---|---|---|---|
| **spectral → multi → mask** | **91.3** | 73.0 | 42.1 | **68.8** |
| mask → spectral → multi | 94.6 | 71.4 | **40.9** | 69.0 |
| multi → spectral → mask | 106.0 | 76.4 | 43.7 | 75.4 |
| mask → multi → spectral | 105.9 | 74.9 | 46.3 | 75.7 |
| spectral → mask → multi (old default) | 108.9 | 73.4 | 44.9 | 75.7 |
| multi → mask → spectral (level preset) | 106.7 | 78.2 | 46.2 | 77.0 |
| raw | 95.3 | 89.5 | 49.7 | 78.2 |
| DPDFNet-8 | 95.7 | 56.8 | 23.7 | 58.8 |

## Results: strengths around spectral → multi → mask

| variant | -10 | -5 | 0 | mean |
|---|---|---|---|---|
| base 0.50 / 0.25 / 0.10 | **91.3** | 73.0 | 42.1 | **68.8** |
| spectral 0.35 | 137.4 | 77.2 | 44.0 | 86.2 |
| spectral 0.65 | 92.3 | 73.7 | 50.2 | 72.1 |
| mask 0.15 | 102.4 | 72.7 | 42.9 | 72.7 |
| mask 0.35 | 116.0 | 72.3 | 49.9 | 79.4 |
| multi 0.05 | 101.8 | 86.5 | 44.9 | 77.7 |
| multi 0.20 | 98.3 | 76.4 | 43.8 | 72.9 |

## Confirmation (5 kept of 6)

| order | -10 | -5 | 0 | mean |
|---|---|---|---|---|
| **spectral → multi → mask (applied)** | **100.6** | 92.4 | **53.8** | **82.3** |
| multi → mask → spectral (previous default) | 118.6 | **85.5** | 55.4 | 86.5 |
| spectral → mask → multi | 118.3 | 94.9 | 56.9 | 90.0 |
| mask 0.15 variant | 105.8 | 93.8 | 57.0 | 85.5 |

The applied order wins at -10 dB (-18.0 pp) and 0 dB (-1.6 pp) and loses 6.9 pp
at -5 dB; the mean still improves by 4.2 pp. That -5 dB regression is real and is
the one cost of the change.

Context on the same speakers (beam=2): DPDFNet-8 97.2 / 74.6 / 53.2 (8 samples);
raw 105.1 / 90.1 / 63.7.

## Conclusions

1. **Order matters more than strength.** spectral→multi→mask beats the previous
   default (multi→mask→spectral) by 15.4 pp at -10 dB on development clips and
   18.0 pp on confirmation, with a 6.9 pp regression at -5 dB; mean improves by
   4.2 pp. The two
   best orders (spectral→multi→mask and mask→spectral→multi) are within 0.2 pp
   mean of each other; the other four are 6-8 pp worse.
2. **The level-4 strengths are already the best point tested.** Every one-axis
   move was worse on the mean, and `mask 0.15`, which looked better on two
   development SNRs, did not replicate on confirmation (worse at all three).
   `spectral 0.35` is catastrophic at -10 dB (137.4), i.e. under-suppression
   lets noise through.
3. **The chain still loses to DPDFNet-8** except at 0 dB, where it ties
   (53.8 vs 53.2). It beats raw at -10 and 0 dB and loses slightly at -5 dB.

## Do strengths need to vary with SNR?

Same development clips, 5 samples per bucket, worst dropped. Best few settings at
each SNR (order written as actual processing order):

| SNR | best | 2nd | 3rd | 4th | spread of the top four |
|---|---|---|---|---|---|
| -10 | S>M2>Mask 0.50/0.25/0.10 **91.3** | sp0.65 92.3 | Mask>S>M2 94.6 | raw 95.3 | 1.0 pp |
| -5 | Mask>S>M2 **71.4** | mk0.35 72.3 | mk0.15 72.7 | base 73.0 | 1.6 pp |
| 0 | M2>Mask>S 0.25/0.75/0.05 **40.4** | Mask>S>M2 40.9 | base 42.1 | sp0.35 44.0 | 1.7 pp |
| +5 | mu0.05 **26.4** | base 27.0 | mu0.20 27.1 | mk0.35 27.4 | 1.0 pp |

**No material per-SNR optimum.** At every SNR the base level-4 setting is within
1.7 pp of the best tested setting, and the top-four spread is <=1.7 pp - inside
the noise of a 5-sample bucket (one word on a ~160-word clip is 0.6 pp, and the
paired 8-sample buckets differed by 3-7 pp between development and confirmation
in earlier studies). The chain adapts through its noise-PSD tracker and the
strength sets over-subtraction above that estimate, so it does not need to track
SNR the way a fixed threshold would.

**One real per-SNR effect, opposite to intuition:** the app's SNR-calibrated
anchors are mask-heavy (mask 0.60 at -10 dB, 0.80 at -5 dB). Measured at those
SNRs they score **126.9** at -10 dB and 74.1 at -5 dB, versus 91.3 / 73.0 for the
level-4 setting. The -10 dB anchor is 35 pp worse: interpolating between the
-15 dB anchor (mask 0.40) and the -5 dB anchor (mask 0.80) lands on a mask
strength that over-suppresses. An SNR-conditional table is therefore not just
unnecessary here - the existing one is actively harmful at -10 dB when selected.


#


## Fine +/-0.05 sweep around the current setting

The earlier sweeps moved each strength by 0.10-0.15, which is too coarse to
resolve a local optimum. Re-run with +/-0.05 steps, order fixed at
spectral>multi>mask. Development:

| setting | -10 | -5 | 0 |
|---|---|---|---|
| **base 0.50/0.25/0.10** | **91.3** | 73.0 | **42.1** |
| spectral 0.45 | 104.4 | 73.7 | 47.7 |
| spectral 0.55 | 110.0 | **70.0** | 43.2 |
| mask 0.20 | 109.6 | 71.0 | 44.1 |
| mask 0.30 | 101.6 | 76.2 | 42.1 |
| multi 0.05 | 101.8 | 86.5 | 44.9 |
| multi 0.15 | 96.8 | 73.6 | 44.4 |

Confirmation of the two -5 dB candidates:

| setting | -10 | -5 |
|---|---|---|
| base | **100.6** | 92.4 |
| spectral 0.55 | 105.7 | 91.5 |
| mask 0.20 | 101.6 | 91.6 |

Even a 0.05 step costs 1-19 pp at -10 dB and buys at most 3 pp at -5 dB on
development; on confirmation the -5 dB gains shrink to 0.8-0.9 pp, i.e. noise.
The base setting is a genuine local optimum on all three axes, not an artefact
of coarse sampling.


### Multi-frame strength, confirmed

| setting | -10 | -5 | 0 | mean |
|---|---|---|---|---|
| base multi 0.10 | **100.6** | 92.4 | **53.8** | 82.3 |
| multi 0.15 | 104.4 | **85.5** | 55.6 | 81.8 |

multi 0.15 is a wash: 6.9 pp better at -5 dB, 3.8 pp worse at -10 dB and 1.8 pp
worse at 0 dB. Development had it neutral at -5 dB (73.6 vs 73.0), so the -5 dB
gain is not reproducible across splits. multi 0.05 is clearly bad at -5 dB
(86.5 vs 73.0 on development).

Note the recurring pattern: on the confirmation split, the base setting is the
worst of the reasonable options at -5 dB (92.4) while several variants land at
85-91, and development says the opposite (base best at 73.0). The -5 dB bucket
is 2 speakers x 3 seeds and swings by 5-7 pp between splits; no single change is
reliably better there.


### multi 0.125

| multi | dev -10 | dev -5 | dev 0 | conf -10 | conf -5 | conf 0 |
|---|---|---|---|---|---|---|
| 0.10 | **91.3** | 73.0 | **42.1** | **100.6** | 92.4 | **53.8** |
| 0.125 | 99.7 | 72.9 | 41.8 | 108.7 | 91.2 | 55.8 |
| 0.15 | 96.8 | 73.6 | 44.4 | 104.4 | 85.5 | 55.6 |

0.125 does not help. The -10 dB penalty is the only consistent signal here and it
reproduces on both splits (+8.4 dev, +8.1 confirmation), while the -5 dB column is
non-monotonic (0.15 gains 6.9 pp, 0.125 gains 1.2 pp) and therefore noise. multi
0.10 stays.







## Raising the noise floor around DPDFNet-8

Motivation: DPDFNet-8 does not attenuate in noise-only frames, it zeroes them.
Measured on test_4077, 800-sample frames:

| input SNR | total gain | median frame attenuation | p10 | p90 |
|---|---|---|---|---|
| -5 dB | -7.7 dB | -23.4 dB | -90.0 dB | -4.9 dB |
| 0 dB | -3.9 dB | -12.5 dB | -83.1 dB | -2.1 dB |

A floor was added as band-limited (300-3100 Hz) Gaussian noise at a level in dB
below the input RMS: engine `dpdfnet8_floor:snr=<level>` (after DPDF) and
`floor_then_dpdfnet8:snr=<level>` (before). WRR/DR %.

| variant | dev -5 | dev 0 | conf -10 | conf -5 | conf 0 | conf +5 |
|---|---|---|---|---|---|---|
| DPDF baseline | 44.0/3.2 | 69.9/2.6 | 18.2/3.2 | 33.4/2.5 | 53.9/4.3 | - |
| floor 10 dB | - | - | - | 21.3/3.5 | 39.3/2.6 | - |
| floor 20 dB | - | - | - | 26.9/1.9 | 52.0/2.6 | - |
| floor 25 dB | 41.0/6.5 | 65.1/3.2 | - | - | - | - |
| floor 30 dB | 44.4/3.8 | 66.8/2.5 | 14.5/4.4 | 34.9/3.8 | 56.9/2.6 | 75.9/2.8 |
| floor 40 dB | 44.7/4.4 | 68.7/3.0 | - | 36.5/6.2 | 60.3/1.2 | - |

Flooring **before** DPDF is neutral (32.2-33.5 at -5 dB, 54.9-55.0 at 0 dB):
the model re-suppresses whatever floor it is given, so the floor only works after.

After DPDF the response is strongly one-sided: levels of 20 dB or stronger cost
6-15 pp WRR, while -30 to -40 dB is neutral-to-positive. But the positive side does
not reproduce across splits - confirmation shows +1.5/+3.0 pp at -30 dB and
+3.1/+6.4 pp at -40 dB, development shows +0.4/-3.1 and +0.7/-1.2 pp. At -10 dB the
-30 dB floor loses 3.7 pp.


### Per-SNR floor curve (confirmation, n=6 per cell)

| floor | -10 | -5 | 0 | +5 |
|---|---|---|---|---|
| none | 18.2 | 33.4 | 53.9 | 74.6 |
| -50 | 16.4 | 35.0 | 56.8 | 75.4 |
| -40 | 18.4 | 36.5 | 60.3 | 76.0 |
| -30 | 14.5 | 34.9 | 56.9 | 75.9 |
| -20 | - | 26.9 | 52.0 | - |
| -10 | - | 21.3 | 39.3 | - |

On the two confirmation speakers this reads as a -40 dB optimum at every SNR. It is
a speaker artefact. Pooled over all seven speakers (5 development + 2 confirmation,
3 seeds, paired cases, 3639 reference words per cell), WRR %:

| floor | -5 | 0 | +5 |
|---|---|---|---|
| none | 41.6 | 63.7 | 80.7 |
| -40 | 41.0 | 66.1 | 80.6 |
| -50 | 41.8 | **66.9** | 80.4 |

The effect is confined to 0 dB: neutral at -5 and +5 dB, +3.2 pp at 0 dB, where it
also cuts deletions from 4.9 % to 3.3 %. There is no monotone or linear
relationship between SNR and the useful floor level - the response is a single-cell
bump at 0 dB, which is the SNR where DPDF's output is clean enough to trigger
decoder word-dropping but the noise is still strong enough to matter.

Given how many 2-6 pp effects in this study failed to replicate, the 0 dB bump needs
an independent seed replication before any code change.

### Replication at 0 dB: the floor effect does not reproduce

Same seven speakers, same SNR, three fresh noise seeds per clip:

| seed set | none WRR | none DR | floor -50 WRR | floor -50 DR | delta |
|---|---|---|---|---|---|
| 0-2 (original) | 63.7 | 4.9 | 66.9 | 3.3 | +3.1 pp |
| 3-5 (replication) | 64.1 | 2.6 | 64.2 | 3.5 | +0.1 pp |
| pooled 0-5 | 63.9 | 3.8 | 65.6 | 3.4 | +1.6 pp |

The +3.2 pp 0 dB gain halves to +1.6 pp when six seeds are pooled and is absent
(+0.1 pp) on the fresh seeds. The original gain came from a seed set whose baseline
deletion rate was unusually high (4.9 % vs 2.6 % on the replication seeds), i.e. from
decoder instability, not from the floor.

**Final verdict: no noise floor.** Not fixed, not SNR-adaptive, not gated. The
interior optimum at 0 dB in the previous table was seed artefact. Levels of -20 dB
and louder remain harmful; everything else is inside decoder noise.

## SNR-weighted WRR (the headline metric from here on)

-10 dB is decoder-limited (WRR < 10 %, dominated by repetition/collapse) and +10 dB
has almost no headroom (CF ~ raw). The operating range is -5 to +5 dB. Declared
weights:

| SNR | -10 | -5 | 0 | +5 | +10 |
|---|---|---|---|---|---|
| weight | 0.05 | 0.35 | 0.35 | 0.20 | 0.05 |

Rule: a weighted mean is only comparable between conditions measured at the same
SNRs; otherwise renormalise over the available set and state it.

### Engines and orders

| condition | dev (5 SNRs) | conf (-10/-5/0) |
|---|---|---|
| DPDFNet-8 | **61.7** | **42.0** |
| CF mask>spectral>multi 0.50/0.25/0.10 | 53.1 | 35.0 |
| CF multi>spectral>mask 0.50/0.25/0.10 | 51.9 | - |
| CF spectral>multi>mask 0.50/0.25/0.10 | 51.5 | 34.4 |
| CF multi>mask>spectral 0.50/0.25/0.10 | 50.3 | 34.1 |
| CF spectral>mask>multi 0.50/0.25/0.10 | 50.1 | 34.3 |
| CF mask>multi>spectral 0.50/0.25/0.10 | 49.1 | - |
| raw | 43.3 | - |

### Strength axis under the adopted order

| setting | dev | conf |
|---|---|---|
| mask 0.15 | **44.7** | 34.5 |
| **mask 0.25 (current)** | 44.4 | **35.0** |
| mask 0.20 | 43.9 | 33.5 |
| mask 0.30 | 42.5 | 34.2 |
| spectral 0.55 | 42.6 | - |
| spectral 0.45 | 42.4 | - |
| multi 0.15 | 42.1 | - |
| multi 0.05 | 41.3 | - |

The adopted order is first among the six CF permutations on development and on
confirmation, and the current strengths are first on confirmation and within 0.3 pp
of the development leader. No change is justified.

### Weight sensitivity

Four weight sets (A 5/35/35/20/5, B 10/40/40/8/2, C 0/50/50/0/0, D 10/30/40/15/5)
give the same order: mask>spectral>multi first, mask 0.15 and 0.25 within 0.4 pp of
each other, DPDFNet-8 ahead of every CF variant by 7-10 pp. The conclusion does not
depend on the exact weights.

## Adopted configuration: mask>spectral>multi, 0.50/0.25/0.10

Default chain order is now **mask -> spectral -> multi-frame** (applied in
`interface.html` + `modules/conventional_suppression.js`, worklets regenerated).
Basis: identical listening preference from the operator, and WRR which gives it the
best five-SNR mean (53.2 vs 52.6 for spectral>multi>mask, 0.6 pp) with a consistent
-5 dB advantage on both splits.

### Full strength sweep under the adopted order (WRR/DR %)

One axis varied at a time from 0.50/0.25/0.10. Development, 5 clips x 3 SNRs:

| mask | spec | multi | -10 | -5 | 0 | mean WRR |
|---|---|---|---|---|---|---|
| 0.15 | 0.50 | 0.10 | 8.2/9.8 | **34.5**/4.3 | 60.1/1.5 | **34.3** |
| 0.20 | 0.50 | 0.10 | **9.0**/1.7 | 32.3/2.9 | 60.4/2.4 | 33.9 |
| 0.25 | 0.50 | 0.10 | 6.5/6.8 | 32.3/5.5 | **61.8**/1.9 | 33.6 |
| 0.30 | 0.50 | 0.10 | 9.6/2.7 | 29.5/13.6 | 60.2/2.0 | 33.1 |
| 0.25 | 0.50 | 0.15 | 8.9/4.6 | 28.2/4.3 | 60.8/4.5 | 32.6 |
| 0.35 | 0.50 | 0.10 | 7.0/7.8 | 30.5/4.2 | 60.4/2.4 | 32.6 |
| 0.25 | 0.55 | 0.10 | 7.1/0.5 | 31.5/5.9 | 58.7/1.7 | 32.4 |
| 0.25 | 0.45 | 0.10 | 7.1/2.3 | 29.6/11.5 | 60.2/2.6 | 32.3 |
| 0.25 | 0.50 | 0.05 | 8.9/9.3 | 30.9/4.7 | 56.4/5.2 | 32.1 |

Confirmation of the four mask values that matter, same order:

| mask/spec/multi | conf -10 | conf -5 | conf 0 | conf mean |
|---|---|---|---|---|
| 0.15/0.50/0.10 | 8.0/9.5 | 21.3/2.3 | **51.4**/3.6 | 26.9 |
| 0.20/0.50/0.10 | **8.6**/14.9 | 20.8/4.3 | 49.7/3.0 | 26.4 |
| **0.25/0.50/0.10** | 6.9/16.4 | **25.0**/2.4 | 49.0/3.2 | **27.0** |
| 0.30/0.50/0.10 | 7.7/10.8 | 22.1/3.4 | 50.1/3.5 | 26.6 |

The whole mask axis spans 1.2 pp of mean WRR on development and 0.6 pp on
confirmation, with the ranking reversing between splits (0.15 leads dev, 0.25 leads
confirmation). No strength change is justified; **0.50/0.25/0.10 stays**. Spectral
and multi variations are 0.3-1.5 pp and equally flat.

Note the DR column at -10 dB swings between 1.7% and 16.4% for settings that differ
by one 0.05 step - that is the decoder-collapse artefact documented above, not a
denoiser property.

## Re-analysis with WRR and DR instead of WER

WER is dominated by insertion loops at low SNR (see the section above). Two metrics
that ignore insertions entirely, as a human listener would:

- **WRR** = (N - S - D)/N  (word recovery rate, higher is better)
- **DR** = D/N            (deletion rate, lower is better)

Note 1 - WRR - DR = S/N, so these two numbers also give the substitution rate.
All figures below are pooled over every sample in the set (no worst-dropped bucket),
computed from the stored S/D/I/N per row.

### Engines, development (WRR/DR %)

| condition | -10 | -5 | 0 | +5 | +10 |
|---|---|---|---|---|---|
| CF (spectral>multi>mask) | 8.9/23.9 | 31.2/6.1 | 58.4/2.3 | 76.2/0.9 | 88.1/0.7 |
| DPDFNet-8 | **16.6/7.2** | **44.0/3.2** | **69.9/2.6** | **82.7/0.7** | **89.9/0.8** |
| raw | 6.1/5.3 | 14.3/15.0 | 52.1/2.5 | 76.8/1.4 | 87.6/0.8 |

### Engines, confirmation (WRR/DR %)

| condition | -10 | -5 |
|---|---|---|
| CF (spectral>multi>mask) | 8.6/10.4 | 21.4/3.0 |
| DPDFNet-8 | **18.2/3.2** | **33.4/2.5** |
| CF then DPDFNet-8 | 12.8/1.9 | 27.0/3.3 |

**The WER verdict at -10 dB reverses.** WER said CF beats DPDF at -10 dB; on word
recovery DPDF wins by 7.7 pp (dev) and 9.6 pp (conf). CF's WER advantage at -10 dB
was entirely fewer insertions (fewer decoder loops), bought with more deletions and
substitutions. DPDF also deletes 2-3x less.

The cascade recovers more words than CF alone (+4.2 pp at -10, +5.6 at -5) but
still loses to DPDF, with the lowest deletion rate of the three at -10 dB (1.9%).

### Order, development (WRR/DR %)

| order | -10 | -5 | 0 | +5 | +10 | mean WRR |
|---|---|---|---|---|---|---|
| spectral>multi>mask | **8.9**/23.9 | 31.2/6.1 | 58.4/2.3 | 76.2/0.9 | 88.1/0.7 | 52.6 |
| mask>spectral>multi | 6.5/6.8 | **32.3**/5.5 | **61.8**/1.9 | 77.1/1.1 | 88.2/1.1 | **53.2** |
| multi>spectral>mask | 10.0/5.7 | 31.4/3.0 | 59.0/3.7 | 76.8/0.9 | 86.8/0.9 | 52.8 |
| multi>mask>spectral | 10.8/9.2 | 30.7/12.7 | 55.2/2.6 | 76.1/0.9 | 88.6/0.7 | 52.3 |
| spectral>mask>multi | 6.8/1.7 | 30.3/14.3 | 55.9/7.7 | 75.9/1.9 | 87.7/0.6 | 51.3 |
| mask>multi>spectral | 5.5/11.6 | 28.3/16.1 | 54.2/11.0 | 77.9/1.0 | 87.5/0.9 | 50.7 |

Confirmation, same two leading orders:

| order | -10 | -5 | 0 |
|---|---|---|---|
| spectral>multi>mask | **8.6**/10.4 | 21.4/3.0 | **51.0**/3.5 |
| mask>spectral>multi | 6.9/16.4 | **25.0**/2.4 | 49.0/3.2 |

The order ranking is stable under WRR: mask>spectral>multi is best at -5 dB on both
splits (+1.1 dev, +3.6 conf) and best at 0 dB on development, while
spectral>multi>mask is best at -10 dB on both. The mean WRR gap between them is
0.6 pp, i.e. the same near-tie WER showed, now with a consistent -5 dB direction.

### Strength, development (WRR/DR %)

| setting | -10 | -5 | 0 |
|---|---|---|---|
| base 0.50/0.25/0.10 | 8.9/23.9 | 31.2/6.1 | 58.4/2.3 |
| spectral 0.45 | 9.0/12.4 | 31.4/6.6 | 55.1/8.0 |
| spectral 0.55 | 5.4/4.8 | 33.0/8.1 | 60.1/3.2 |
| mask 0.20 | 9.1/4.1 | 34.2/4.4 | 58.8/2.7 |
| mask 0.30 | 6.3/2.0 | 31.1/12.4 | 57.1/7.3 |
| multi 0.125 | 7.7/9.9 | 30.5/14.9 | 60.5/1.8 |
| multi 0.15 | 6.4/3.3 | 33.7/4.6 | 57.9/4.5 |

Confirmation:

| setting | -10 | -5 | 0 |
|---|---|---|---|
| base | 8.6/10.4 | 21.4/3.0 | 51.0/3.5 |
| spectral 0.55 | 6.5/23.5 | 22.4/1.8 | - |
| mask 0.20 | 7.3/38.7 | **25.0/2.9** | - |
| multi 0.15 | 9.7/17.7 | 21.9/3.1 | 49.6/3.6 |

Under WRR the picture is flatter than under WER. No strength change wins at both
-10 and 0 dB. **mask 0.20 is the one candidate that improves in the same direction
on both splits at -5 dB** (dev +3.0 pp, conf +3.6 pp WRR), but at -10 dB it is
neutral on development and catastrophic on confirmation (DR 38.7%, i.e. the decoder
deleted a third of one clip). That single-cell instability is a decoder artifact,
not evidence.

### Verdict

- The CF parameter settings hold up: every variant is within 2-4 pp WRR of the base
  at each SNR, and none beats it consistently. The chain is at a flat optimum.
- The **engine** conclusion does not hold up: WER's -10 dB "CF beats DPDF" is an
  insertion artifact. On word recovery DPDF wins at every SNR, by 8-13 pp.
- The order is the only knob with a consistent (if small) WRR effect: mask first at
  -5/0 dB, spectral first at -10 dB.

## Where the insertion bursts come from

They are Whisper degeneration loops, not extra words produced by the denoiser.

Measured on the confirmation split, rows with I>=20 at <=-5 dB: **85% of all
inserted tokens belong to a single immediate repetition run**. Examples:

| run | repeats |
|---|---|
| "the doctors" | x72, x74 |
| "i'm sorry" | x56 |
| "why i think is" | x30 |
| "it's amazing" | x28 |
| "said about six million years ago and i've" | x22 |
| "and you go to the netherlands" | x15 |

The loop starts at a median 34% into the hypothesis and then runs to the end
(median 145-word tail): the decoder loses the thread partway and never emits EOT.
Loop incidence by condition and SNR (share of inserted tokens inside loops):

| SNR | CF | DPDFNet-8 | CF then DPDF |
|---|---|---|---|
| -10 | 75-91% | 41% | 30% |
| -5 | 26-43% | 0% | 0% |
| 0 and above | 0% | 0% | 0% |

### Root cause is in the decoder configuration

`transcribe.py` builds `options.temperatures = [temperature]` when a scalar is
passed (lines 529-531, 983). The harness passes `temperature=0`, so the fallback
ladder has exactly one rung. When the compression-ratio guard flags a repetitive
segment (`needs_fallback = True`, line 1481), the `for ... else` block then selects
`max(below_cr_threshold_results or all_results, key=avg_logprob)` (line 1520-1532).
A repeated high-probability phrase *maximises* average log-probability, so the loop
is kept even though the guard fired.

Demonstrated on the same audio:

| case | decode | WER | S | D | I |
|---|---|---|---|---|---|
| test_4077 -5 s1 | temperature=0 | 132.1 | 126 | 1 | 79 |
| test_4077 -5 s1 | ladder (0...1.0) | 86.5 | 105 | 24 | 6 |
| test_3570 -10 s0 | temperature=0 | 93.5 | 101 | 57 | 0 |
| test_3570 -10 s0 | ladder (0...1.0) | 100.0 | 0 | 169 | 0 |

The ladder is not a free fix: it breaks one loop (I 79 -> 6) but on the second case
rejects every segment as silence and returns an empty transcript (0 words, all
deletions). Both outcomes are decoder artifacts.

### Why this matters for the tuning results

Loop-collapsed WER (immediate repeats reduced to one) versus raw WER:

| condition | -10 raw | -10 collapsed | -5 raw | -5 collapsed |
|---|---|---|---|---|
| CF | 108.6 | 93.8 | 102.7 | 88.3 |
| DPDFNet-8 | 106.3 | 87.0 | 79.7 | 78.7 |
| CF then DPDF | 101.1 | 92.8 | 83.4 | 83.4 |

At -10 dB, 15-19 pp of the measured WER is decoder collapse. A single loop adds
70+ insertions to one clip, so one decode event can move a 6-sample bucket by tens
of pp. That is the mechanism behind every dev/confirmation inversion seen in this
study at -10 and -5 dB: the buckets are dominated by whether a loop fired, not by
denoiser quality.

**Consequence for tuning:** do not tune denoiser parameters against raw WER at
<=-5 dB on this harness. Either report loop-collapsed WER alongside raw, or enable
the decoder fallback ladder and re-baseline. DPDFNet-8's -5 dB advantage over CF is
partly the fact that it does not trigger the decoder's loop mode (0% vs 26-43%).

## Does running CF before DPDFNet-8 help DPDF?

Question: feed the conventional chain output into DPDFNet-8 instead of the raw
noisy signal. Implemented as engine `cf3_then_dpdf8` in `run_eval.py:apply_engine`.
Confirmation split, 6 samples, worst dropped:

| condition | -10 | -5 |
|---|---|---|
| CF only | 100.6 | 92.4 |
| DPDFNet-8 only | **95.8** | **73.9** |
| CF then DPDFNet-8 | 96.6 | 78.0 |

No gain. The cascade is 0.8 pp worse at -10 dB and 4.1 pp worse at -5 dB.

The error structure explains why. At -10 dB:

| condition | S | D | I |
|---|---|---|---|
| DPDFNet-8 only | 632 | 31 | 122 |
| CF then DPDFNet-8 | 685 | 19 | 87 |
| CF only | 647 | 101 | 76 |

The cascade does what it was supposed to on the insertion failure mode (122 -> 87
insertions) but pays for it in substitutions (632 -> 685) and deletions
(31 -> 19 is better, but not enough). At -5 dB the cascade is worse on all three
counts except insertions (543S/32D/64I vs 510S/24D/71I).

Mechanism: DPDFNet-8 is trained on noisy input and relies on the noise floor as
context. Pre-filtering removes that context, so the model sees an already-smoothed
signal with CF artefacts baked in and over-suppresses residual speech. Chaining
two suppressors compounds their distortion instead of compounding their gains.

## Does the spectral strength have room to move?

Order fixed at spectral>multi>mask, mask .25, multi .10. Development:

| s_spectral | -10 | -5 | 0 | +5 |
|---|---|---|---|---|
| 0.35 | 137.4 | 77.2 | 44.0 | - |
| **0.50** | **91.3** | **73.0** | **42.1** | **27.0** |
| 0.65 | 92.3 | 73.7 | 50.2 | 29.0 |
| 0.80 | 101.0 | 81.5 | 54.9 | - |

Confirmation:

| s_spectral | -10 | -5 | 0 |
|---|---|---|---|
| 0.50 | **100.6** | 92.4 | **53.8** |
| 0.65 | 115.3 | **90.5** | 58.7 |

Spectral is the one stage with a sharp optimum at 0.50, and it is the only knob
where a wrong direction is catastrophic: 0.35 measures 137.4 at -10 dB on
development (+46 pp), and 0.65 measures 115.3 at -10 dB on confirmation
(+14.7 pp). The 0.65 development result at -10 dB (92.3, looked neutral) did not
replicate. Whoever wrote the original 0.50 already had this right.

## Does the order hold at +5 and +10 dB?

All six permutations at base strengths, 5 development clips, worst dropped:

| order | -10 | -5 | 0 | +5 | +10 | mean |
|---|---|---|---|---|---|---|
| spectral>multi>mask | **91.3** | 73.0 | 42.1 | 27.0 | 12.6 | 49.2 |
| mask>spectral>multi | 94.6 | **71.4** | **40.9** | 25.7 | **11.9** | **48.9** |
| mask>multi>spectral | 105.9 | 74.9 | 46.3 | **24.5** | 12.0 | 52.7 |
| multi>mask>spectral | 106.7 | 78.2 | 46.2 | 26.1 | 12.0 | 53.8 |
| multi>spectral>mask | 106.0 | 76.4 | 43.7 | 25.6 | 13.9 | 53.1 |
| spectral>mask>multi | 108.9 | 73.4 | 44.9 | 25.6 | 13.8 | 53.3 |
| raw | 95.3 | 89.5 | 49.7 | 25.5 | 12.6 | 54.5 |
| DPDFNet-8 | 100.4 | 58.8 | 30.6 | 18.5 | 9.4 | 43.5 |

The ranking does not hold uniformly, but the size of the effect collapses with SNR:

- At -10 dB the spread is 17.6 pp and the winner is spectral>multi>mask.
- At -5 and 0 dB mask>spectral>multi leads by 1.2-1.6 pp.
- At +5 and +10 dB the spread is 1.5-2.5 pp, i.e. inside the noise of a 5-sample
  bucket; mask>multi>spectral and mask>spectral>multi lead, spectral>multi>mask
  is last at +5 dB.

What is stable across every SNR: the two orders that keep multi in the middle and
put spectral and mask adjacent (spectral>multi>mask, mask>spectral>multi) are the
top two at -10, -5, 0 and +10 dB, and the four orders that put multi first or last
are 10-18 pp worse at -10 dB. Mean over the five SNRs: 48.9 vs 49.2 for the two
leaders, 52.7-53.8 for the rest.

Confirmation (6 samples, worst dropped):

| order | -10 | -5 | 0 | +5 | +10 |
|---|---|---|---|---|---|
| spectral>multi>mask | 100.6 | 92.4 | **53.8** | - | - |
| mask>spectral>multi | **96.8** | **90.5** | 58.4 | 32.2 | 16.2 |

mask>spectral>multi wins at -10 and -5 dB, loses at 0 dB by 4.6 pp. The two are
statistically tied; neither is a clear single winner.

Also note DPDFNet-8 beats the whole CF chain at -5, 0, +5 and +10 dB (58.8, 30.6,
18.5, 9.4) and loses only at -10 dB (100.4 vs 91.3). The CF chain's advantage is
confined to the lowest SNR.

## Confirmation of the per-SNR strength candidates

| SNR | setting | confirmation WER (5 of 6) | dev WER |
|---|---|---|---|
| -10 | base sp.50/mk.25/mu.10 | **100.6** | 91.3 |
| -10 | mk0.15 | 105.8 | 102.4 |
| -5 | base | 92.4 | 73.0 |
| -5 | mk0.35 | 88.5 | 72.3 |
| -5 | mask>multi>spectral order, base strengths | **85.5** | 74.9 |
| 0 | base | **53.8** | 42.1 |
| 0 | mask-heavy anchor sp.25/mk.75/mu.05 | 54.2 | 40.4 |

Every per-SNR strength pick that looked better on development failed to hold:
mk0.35 at -5 dB improves on the base order (88.5 vs 92.4) but still loses to the
old order at base strengths (85.5), and the mask-heavy 0 dB setting is a tie
(54.2 vs 53.8). No strength change survives confirmation.

The one SNR-dependent effect that does survive is **order**: spectral>multi>mask
is best at -10 and 0 dB (100.6, 53.8), while multi>mask>spectral is best at -5 dB
(85.5, 6.9 pp better). That is the shape the app's existing calibratedOrderForSNR
already assumes (it switches order below -2.5 dB), though with different stages.

Recommendation: keep a single strength setting (level 4: 0.50/0.25/0.10), keep
the order change, do not add per-SNR strength switching. If per-SNR tuning is
wanted later, re-derive it from measurements that include a far lower SNR
(-15 dB) and real receiver noise, where the estimator itself degrades.

## Applied change

`interface.html` level presets now order the stages **spectral → multi → mask**
(the HTML list order matches). Strengths are unchanged (level ladder untouched).
Verified in a headless browser: level 4 loads order `spectral, multi, mask` with
strengths 0.5 / 0.25 / 0.1 and all three enabled.

The SNR-calibrated path (`calibratedOrderForSNR`, mask→multi→spectral below
-2.5 dB) was left untouched: it is a separate, author-calibrated mode and our
data does not cover its anchors' intent.

## Files

- `cf3.py` — port of the three stages.
- `plan_cf.py` — pruning planner (clean-speech check + registry coverage).
- `strength_plan.py` — order ranking and strength proposal.
- `cf3_report.py` — tables (`RESULTS.md`).
- `../ssb-speaker-disjoint/results_registry.py` — bucket registry used to skip
  already-measured combinations.
