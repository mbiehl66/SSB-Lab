# RTTY: streamed conventional filter level 1 and per-stage parameter screen

**2026-11-22** · [Successful GitHub Actions run](https://github.com/mbiehl66/SSB-Lab/actions/runs/45035425702) · [Experimental branch](https://github.com/mbiehl66/SSB-Lab/tree/experiment/trained-dpdf8-digital-stream-20261122)

## Status and method

All four jobs completed successfully. We evaluated **26** application conventional-filter profiles, each on **16 paired known-text cases** (two different messages/noise seeds × eight conditions), plus **two 6-second noise-only controls**. At each setting the test instantiates the **actual app-generated JavaScript `worklets/live_worklet.js`**, maintaining DSP state across continuous 128-sample frames at 48 kHz. The resulting audio is passed to the staged GPLv3+ `pydigi_vendor.rtty_streaming.StreamingRTTY` in sequential 4,096-sample blocks. This receiver uses 45.45 baud, 170 Hz shift, 915/1085 Hz mark/space at 1 kHz centre, US-TTY Baudot (`use_ita2=False`), and disabled AFC/DCD for comparability. The output is compared against the known reference using Levenshtein CER (insertions, substitutions and deletions).

The interference scenarios comprise original clean signal, Gaussian −5 dB, Gaussian 0 dB with 12 dB QSB, Gaussian −12 dB, off-air recorded HF interference at 0 dB, +6 dB interfering RTTY 180 Hz away, +3 dB interfering RTTY 50 Hz away, and +3 dB interfering RTTY 170 Hz away. The HF recording contains actual transmissions; it is *not* noise-only. Noise-only tests are separate. A 170 Hz-offset competitor overlaps one desired mark/space frequency.

Bandpass is the application's 820–1180 Hz audio band for the 1000 Hz RTTY centre, preserving both keying tones. The conventional stages run in the production order **multi → mask → spectral** at strengths L1=(.02,.18,.28), L2=(.04,.20,.34), L3=(.06,.22,.39). One-factor tests and leave-one-out/single-stage tests manipulate only the app's worklet parameters. All notches, blankers, neural stages, time gates and output level matching were off. **Production `main` is unchanged.**

## Complete results, all 26 profiles

`mean CER` and stage-specific figures below are the unweighted mean of 16 per-message CERs. The `broadband` and `adjacent` means refer to 8 and 6 per-message cases respectively, so they must not be interpreted as a balanced exposure-frequency estimate. Noise false characters are the total over 12 seconds.

| Profile | Mean CER | Broadband CER | Adjacent-channel CER | First-eight CER | Noise-only false chars |
|---|---:|---:|---:|---:|---:|
| `raw` | 50.20% | 35.94% | 85.94% | 42.97% | 27 |
| `bp_only` | 49.80% | 35.55% | 85.42% | 43.75% | 25 |
| `level1` | 50.00% | 36.33% | 84.90% | 43.75% | 28 |
| `bp_level1` | 50.00% | 35.94% | 85.42% | 42.97% | 25 |
| `level2` | 51.37% | 39.06% | 84.90% | 42.97% | 27 |
| `bp_level2` | 49.61% | 35.94% | 84.38% | 42.19% | 25 |
| `level3` | 50.98% | 38.67% | 84.38% | 42.97% | 28 |
| `bp_level3` | 51.17% | 39.84% | 83.33% | 42.97% | 23 |
| `multi_only2` | 50.39% | 36.33% | 85.94% | 43.75% | 28 |
| `without_multi2` | 49.80% | 35.94% | 84.90% | 42.97% | 27 |
| `mask_only2` | 50.00% | 36.33% | 84.90% | 43.75% | 26 |
| `without_mask2` | 51.76% | 39.45% | 85.42% | 42.97% | 28 |
| `spectral_only2` | 51.56% | 39.06% | 85.42% | 42.97% | 27 |
| `without_spectral2` | 50.00% | 36.33% | 84.90% | 43.75% | 27 |
| `multi_low_vs2` | 49.80% | 35.94% | 84.90% | 42.97% | 28 |
| `multi_high_vs2` | 51.37% | 39.06% | 84.90% | 42.97% | 27 |
| `mask_low_vs2` | 51.37% | 39.06% | 84.90% | 42.97% | 28 |
| `mask_high_vs2` | 49.80% | 35.94% | 84.90% | 42.97% | 27 |
| `spectral_low_vs2` | 50.00% | 36.33% | 84.90% | 43.75% | 28 |
| `spectral_high_vs2` | 51.37% | 39.06% | 84.90% | 42.97% | 27 |
| `bp_without_multi2` | 49.80% | 35.94% | 84.90% | 42.97% | 24 |
| `bp_without_mask2` | 51.76% | 39.45% | 85.42% | 42.97% | 25 |
| `bp_without_spectral2` | 50.00% | 35.94% | 85.42% | 43.75% | 24 |
| `bp_multi_only2` | 50.59% | 36.72% | 85.94% | 42.19% | 25 |
| `bp_mask_only2` | 49.80% | 35.55% | 85.42% | 43.75% | 23 |
| `bp_spectral_only2` | 51.76% | 39.45% | 85.42% | 42.97% | 24 |

## Condition-level audit of principal configurations

| Configuration | Clean | Gaussian -5 dB | Gaussian 0 dB + QSB | Gaussian -12 dB | HF-recording 0 dB | 50 Hz +3 dB | 170 Hz +3 dB | 180 Hz +6 dB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `raw` | 0.00% | 17.19% | 43.75% | 82.81% | 0.00% | 73.44% | 87.50% | 96.88% |
| `bp_only` | 0.00% | 15.63% | 43.75% | 82.81% | 0.00% | 71.88% | 87.50% | 96.88% |
| `level1` | 0.00% | 17.19% | 43.75% | 84.38% | 0.00% | 71.88% | 87.50% | 95.31% |
| `level2` | 0.00% | 31.25% | 42.19% | 82.81% | 0.00% | 71.88% | 87.50% | 95.31% |
| `level3` | 0.00% | 31.25% | 42.19% | 81.25% | 0.00% | 71.88% | 85.94% | 95.31% |
| `bp_level1` | 0.00% | 15.63% | 43.75% | 84.38% | 0.00% | 73.44% | 87.50% | 95.31% |
| `bp_level2` | 0.00% | 15.63% | 43.75% | 84.38% | 0.00% | 71.88% | 85.94% | 95.31% |
| `bp_level3` | 0.00% | 28.13% | 43.75% | 87.50% | 0.00% | 70.31% | 85.94% | 93.75% |
| `bp_without_mask2` | 0.00% | 28.13% | 43.75% | 85.94% | 0.00% | 73.44% | 87.50% | 95.31% |
| `bp_without_multi2` | 0.00% | 15.63% | 43.75% | 84.38% | 0.00% | 71.88% | 85.94% | 96.88% |
| `bp_without_spectral2` | 0.00% | 15.63% | 45.31% | 82.81% | 0.00% | 71.88% | 87.50% | 96.88% |

## Interpretation

- **Best screened overall mean RTTY CER:** `bp_level2`, 49.61%, versus 50.20% raw (difference **0.59 percentage points**). **Bandpass only**, 49.80%, is a near-tie (difference just 0.20 points). These differences are **not** statistically established with two seeded messages.
- **Level 1:** 50.00% versus level 2 alone 51.37% and level 3 alone 50.98%. Without bandpass, stronger levels worsened mean CER compared with raw.
- **Removing the mask is not transferable from PSK31 to RTTY.** `bp_without_mask2` scored 51.76%, worse than raw and worse than complete `bp_level2`. `bp_without_multi2` scored 49.80%. Stage strength and enablement both matter, but the effects are mostly small or case-specific.
- **Gaussian -5 dB caution:** Raw 17.19%, conventional level 2 alone 31.25%, conventional level 3 alone 31.25%, bandpass + level 2 15.63%. Bandpass prevents some degradation from the conventional chain in this case.
- **Adjacent interferers remain a serious blocker:** 170 Hz offset +3 dB gives 85.94% CER even with best screened filter, and 180 Hz offset +6 dB gives 95.31% CER. A broadband suppression chain cannot separate equal/overlapping tonal components reliably.
- **Noise-only false outputs:** Raw 27 characters in 12 seconds, `bp_level2` 25, bandpass only 25; these are not resolved by filter tuning. The staged RTTY receiver **explicitly disables data-carrier detect (DCD)**; properly gating text on a tested carrier/quality criterion is an implementation issue, not evidence that a stronger noise filter should be used.
- **Onset and timing:** first-eight-character CER is reference-aligned edit operations, not calibrated start-time onset latency. It cannot independently locate the lost first few milliseconds.

## Implementation implications for SSB Lab

1. **Proceed with internal RTTY/PSK streaming decoder integration on a feature branch**, retaining the existing fldigi path as a fallback. The current `ssb/digital/digital.py` delegates RTTY and PSK to fldigi; this test's staged pydigi modem code is not currently wired into live `DigitalSession.feed`.
2. For RTTY, implement an **initial bandpass-only selectable profile** (1000-Hz centre tested, 820–1180 Hz passband), with **bandpass + full conventional level 2 as an experimental alternative**; do not declare the latter objectively superior. Keep neural and notches off by default.
3. For PSK31, earlier tests on the same branch identified bandpass + multi .04 + spectral .34, mask off as an **experimental candidate**. Do not apply that PSK setting automatically to RTTY, where this screen found it harmful.
4. Preserve per-session DSP/modem state, tuneable audio centre, RTTY mark/space, streaming packet continuity, and UI mode ownership. Test DCD/squelch gating against weak signals and noise-only false characters before shipping an always-on text display. Check ITA2 and US-TTY interoperability and modem-licence obligations for GPLv3+ source.
5. Before switching production defaults, run independent station recordings and real-browser end-to-end tests. The current experiments establish a reproducible engineering direction but are only a **two-seed exploratory selection screen**, using same-project generated transmissions and Node-simulated live AudioWorklets rather than macOS audio I/O.

**Measured conclusion:** yes, conventional stage settings can change RTTY CER, but the near-tie between bandpass only and bandpass + level 2 is too small for a confident recommendation to always engage conventional suppression. The negative effect of disabling mask in the bandpass + level 2 configuration makes the case for mode-specific profiles.

