# Streaming PSK31 conventional-filter level 1 and individual-stage screen

**Experiment:** 2026-11-22 | **GitHub Actions:** https://github.com/mbiehl66/SSB-Lab/actions/runs/45033021742 | **Branch:** experiment/trained-dpdf8-digital-stream-20261122

## Experimental protocol

The application's *generated* `worklets/live_worklet.js` code is executed at 48 kHz with persistent DSP state across contiguous 128-sample AudioWorklet render quanta in Node.js. The staged GPLv3+ pydigi streaming receivers decode successive 4096-sample chunks. **This is not an offline STFT comparison; it is also not live hardware or fldigi.** Each seed uses the same known-text PSK message and impairment realization for every profile, with a new clean processor state per profile. No neural filter, notch, blanker, gate or output level-matching stage is used. Bandpass is 945–1055 Hz for PSK31.

Production level strengths: L1=(multi 0.02, mask 0.18, spectral 0.28), L2=(0.04,0.20,0.34), L3=(0.06,0.22,0.39). All stages use their production implementation and the order multi→mask→spectral. One-factor tests change one strength from level 2 to its level-1 or level-3 value while holding other strengths unchanged. Single-stage and leave-one-stage-out tests likewise use production code.

Each PSK mode has two distinct original messages/noise seeds × seven noise conditions: clean, Gaussian -5 dB, 0 dB Gaussian with 12 dB fading, 30 Hz adjacent interferer +6 dB, recorded on-air HF interference 0 dB (contains transmissions), Gaussian -12 dB, and 50 Hz adjacent interferer +3 dB. Mean CER is an unweighted mean of fourteen per-message CERs, **not a pooled character count**. First-eight-character CER is edit-operation aligned; it is not a measurement of exact transition milliseconds.

Limitations: pilot n=2 seed realizations per condition; strong 30 Hz interferer contributes disproportionally to total CER; receivers are staged experimental pydigi, not independently generated off-air PSK text or current production fldigi; Node worklet timing is deterministic rather than macOS browser/USB/HF realtime. No confidence interval or holdout is established.

## Completed QPSK31 (2 seeds, 14 cases)

| Filter configuration | Mean CER | First-eight CER | 30 Hz adjacent +6 dB CER | Gaussian -12 dB CER |
|---|---:|---:|---:|---:|
| `raw` | 15.40% | 22.32% | 93.02% | 11.32% |
| `bp_only` | 15.25% | 19.64% | 96.51% | 7.93% |
| `level1` | 14.91% | 21.43% | 91.86% | 10.21% |
| `bp_level1` | 15.26% | 19.64% | 95.40% | 9.10% |
| `level2` | 13.25% | 19.64% | 80.23% | 10.21% |
| `bp_level2` | 14.60% | 19.64% | 90.75% | 9.10% |
| `level3` | 16.05% | 21.43% | 96.51% | 10.21% |
| `bp_level3` | 14.76% | 19.64% | 91.91% | 9.10% |
| `multi_only2` | 15.41% | 20.54% | 96.51% | 10.21% |
| `without_multi2` | 13.09% | 19.64% | 79.07% | 10.21% |
| `mask_only2` | 13.09% | 18.75% | 80.23% | 10.21% |
| `without_mask2` | 15.58% | 21.43% | 96.51% | 10.21% |
| `spectral_only2` | 15.41% | 20.54% | 96.51% | 10.21% |
| `without_spectral2` | 13.09% | 18.75% | 80.23% | 10.21% |
| `multi_low_vs2` | 14.25% | 21.43% | 87.21% | 10.21% |
| `multi_high_vs2` | 13.10% | 18.75% | 80.34% | 10.21% |
| `mask_low_vs2` | 13.60% | 19.64% | 82.66% | 10.21% |
| `mask_high_vs2` | 15.26% | 21.43% | 94.29% | 10.21% |
| `spectral_low_vs2` | 13.25% | 19.64% | 80.23% | 10.21% |
| `spectral_high_vs2` | 12.75% | 19.64% | 73.41% | 10.21% |
| `bp_without_multi2` | 15.26% | 19.64% | 95.40% | 9.10% |
| `bp_without_mask2` | 11.89% | 16.96% | 71.81% | 9.10% |
| `bp_without_spectral2` | 14.60% | 19.64% | 90.75% | 9.10% |
| `bp_multi_only2` | 15.42% | 19.64% | 95.40% | 10.21% |
| `bp_mask_only2` | 14.26% | 16.96% | 88.42% | 9.10% |
| `bp_spectral_only2` | 15.43% | 19.64% | 95.40% | 10.26% |

### QPSK31 interpretation

- Raw CER 15.40%, level-1 14.91%, level-2 13.25%, level-3 16.05%.
- The screen's lowest mean CER is `bp_without_mask2` 11.89%, versus `bp_level2` 14.60% and raw 15.40%. This reflects the 30 Hz adjacent-station condition in particular (71.81% vs raw 93.02%).
- Increasing only the spectral stage from .34 to .39 while holding multi=.04 and mask=.20 yielded 12.75% CER. Removing mask without bandpass did **not** help (`without_mask2` 15.58%), indicating a bandpass × mask interaction, not a universally harmful mask.
- The highest QPSK performance in this tiny set is an exploratory parameter-selection result, not production proof. Independent additional seed/transmitter/noise validation is required before changing defaults.

## BPSK31

The BPSK31 results are now complete and documented in the next section.


### Completed BPSK31 (2 seeds, 14 cases)

Both BPSK31 GitHub jobs succeeded. Results are the same 26 streaming filter configurations and seven conditions per seed as QPSK31, but with the BPSK31 receiver. Mean unweighted CERs are not independent character-pool estimates.

| Filter configuration | Mean CER | First-eight CER | 30 Hz adjacent +6 dB CER | Gaussian -12 dB CER | Seed 0 mean CER | Seed 1 mean CER |
|---|---:|---:|---:|---:|---:|---:|
| `raw` | 5.33% | 10.71% | 22.53% | 11.32% | 3.99% | 6.67% |
| `bp_only` | 5.64% | 15.18% | 21.37% | 14.65% | 3.65% | 7.62% |
| `level1` | 4.03% | 13.39% | 15.81% | 11.32% | 2.99% | 5.08% |
| `bp_level1` | 4.19% | 12.50% | 15.76% | 11.32% | 2.99% | 5.40% |
| `level2` | 4.67% | 11.61% | 20.21% | 11.37% | 2.99% | 6.35% |
| `bp_level2` | 4.19% | 12.50% | 15.76% | 11.32% | 2.99% | 5.40% |
| `level3` | 4.03% | 13.39% | 15.76% | 11.37% | 2.99% | 5.08% |
| `bp_level3` | 5.97% | 16.07% | 27.08% | 11.32% | 4.32% | 7.62% |
| `multi_only2` | 4.37% | 13.39% | 15.81% | 11.32% | 3.65% | 5.08% |
| `without_multi2` | 4.50% | 11.61% | 20.21% | 10.21% | 2.66% | 6.35% |
| `mask_only2` | 4.37% | 13.39% | 15.81% | 11.32% | 3.65% | 5.08% |
| `without_mask2` | 4.03% | 13.39% | 14.65% | 12.48% | 2.99% | 5.08% |
| `spectral_only2` | 4.51% | 11.61% | 19.10% | 11.37% | 2.99% | 6.03% |
| `without_spectral2` | 4.37% | 13.39% | 15.81% | 11.32% | 3.65% | 5.08% |
| `multi_low_vs2` | 3.88% | 13.39% | 14.65% | 11.37% | 2.99% | 4.76% |
| `multi_high_vs2` | 4.67% | 11.61% | 20.21% | 11.37% | 2.99% | 6.35% |
| `mask_low_vs2` | 4.67% | 11.61% | 21.37% | 10.21% | 2.99% | 6.35% |
| `mask_high_vs2` | 3.88% | 13.39% | 14.65% | 11.37% | 2.99% | 4.76% |
| `spectral_low_vs2` | 4.19% | 13.39% | 18.04% | 10.21% | 2.99% | 5.40% |
| `spectral_high_vs2` | 4.03% | 13.39% | 15.76% | 11.37% | 2.99% | 5.08% |
| `bp_without_multi2` | 3.87% | 12.50% | 14.65% | 11.32% | 2.66% | 5.08% |
| `bp_without_mask2` | 3.41% | 7.14% | 7.98% | 13.59% | 3.32% | 3.49% |
| `bp_without_spectral2` | 4.84% | 12.50% | 15.76% | 12.43% | 3.65% | 6.03% |
| `bp_multi_only2` | 5.02% | 12.50% | 16.98% | 12.43% | 4.32% | 5.71% |
| `bp_mask_only2` | 4.69% | 12.50% | 16.98% | 12.43% | 3.99% | 5.40% |
| `bp_spectral_only2` | 4.99% | 10.71% | 17.98% | 14.70% | 2.99% | 6.98% |

### Cross-mode results and limitations

| Profile | BPSK31 CER | QPSK31 CER |
|---|---:|---:|
| `raw` | 5.33% | 15.40% |
| `level1` | 4.03% | 14.91% |
| `level2` | 4.67% | 13.25% |
| `level3` | 4.03% | 16.05% |
| `bp_only` | 5.64% | 15.25% |
| `bp_level1` | 4.19% | 15.26% |
| `bp_level2` | 4.19% | 14.60% |
| `bp_level3` | 5.97% | 14.76% |
| `without_mask2` | 4.03% | 15.58% |
| `bp_without_mask2` | 3.41% | 11.89% |
| `spectral_high_vs2` | 4.03% | 12.75% |
| `without_multi2` | 4.50% | 13.09% |

- **Level 1 compared with level 2**: BPSK31 4.03% vs 4.67%, and QPSK31 14.91% vs 13.25%. There is no universal monotonic improvement with stronger suppression.
- The lowest screened mean CER in **both modes** is `bp_without_mask2` (bandpass on, multi=.04, mask disabled, spectral=.34): BPSK31 3.41% vs raw 5.33%; QPSK31 11.89% vs raw 15.40%. The pattern occurs in both seeded mean CERs, but this configuration was selected from 26 profiles using those same cases.
- Most of the gain is from **30 Hz adjacent-channel +6 dB**: BPSK31 raw 22.53% vs `bp_without_mask2` 7.98%; QPSK31 raw 93.02% vs `bp_without_mask2` 71.81%. This is a targeted interference result, not a general AWGN advantage.
- In the **BPSK31 Gaussian -12 dB case**, `bp_without_mask2` is worse than raw: 13.59% versus 11.32%; this precludes an unconditional claim that the selected filter is globally better.
- **Spectral-only strength tuning** also makes a difference: increasing the level-2 spectral strength from .34 to .39 while holding multi=.04, mask=.20 gives BPSK31 4.03% and QPSK31 12.75%. Removing mask **without bandpass** is not uniformly beneficial.
- BPSK31 `bp_without_mask2` is 3.32% in seed 0 and 3.49% in seed 1, vs raw 3.99% and 6.67%. QPSK31 seed-specific differences and the entire 26-profile table are above.

**Decision:** these data support that stage-level changes affect CER and identify `bp_without_mask2` as a candidate for a pre-registered, independent held-out validation, **not** a new production default. No changes were made to main, normal bandpass settings, notch filtering, or neural suppression. GitHub Actions retains every per-case row as a JSON artifact for 90 days and the aggregate results are persisted here.
