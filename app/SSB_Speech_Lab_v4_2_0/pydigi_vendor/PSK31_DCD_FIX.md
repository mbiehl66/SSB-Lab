# PSK31 long-QSO receive audit and squelch correction (2026-11-20)

GPL-3.0-or-later source attributed to
[ckoval7/pydigi](https://github.com/ckoval7/pydigi),
upstream revision `99646af82ab2ddb7b274bc731ace64ec792bc883`.
The corrected source remains GPLv3+; see `LICENSE`.

## Reproduced symptom

The same independently synthesized **194-character** clean 31.25-baud
differential-BPSK signal at 1 kHz was decoded with two receive APIs,
crossed with squelch enabled and disabled. The production streaming API
uses a 48 kHz → 8 kHz persistent FIR and pydigi's default
`EnergyDCD` gate. Measurements before the fix:

| RX API | Squelch | Actual decoded characters | Edit-distance CER |
| --- | --- | ---: | ---: |
| Direct 8 kHz | off | 194 / 194 | 0% |
| Direct 8 kHz | on | 99 / 194 | 48.97% |
| Streaming 48 kHz | off | 194 / 194 | 0% |
| Streaming 48 kHz | on | 100 / 194 | 48.45% |

This proves the observed clean long-QSO failure is in **squelch
carrier gating**, not lost streaming samples, varicode parsing or
cumulative 31.25-baud timing drift. At failure, `symbols_received`
still approached 1,769 and the constellation phase-coherence metric
remained about 100/100, but `dcd_active` became false.

## Cause and correction

The original pydigi `EnergyDCD.update` was called with a **single
filtered symbol**; its algorithm estimates noise floor from this
symbol's energy. During a sustained valid PSK31 carrier it gradually
learns the *wanted signal* into the noise estimate and eventually
closes squelch. It is not a calibrated SNR measurement.

The experimental correction in `modems/psk_decoder.py` instead uses
a 50-symbol phase-coherence moving average already tracked by the
decoder, with *hysteretic* squelch thresholds: open at metric >=22 and
remain open above metric >=12 (metric scale 0–100). These numbers are
engineering candidate thresholds, not calibrated SNR, percent
confidence or verified receiver sensitivity. The symbol timing
mechanism and varicode state machine were not changed; AFC remains OFF.
The legacy `EnergyDCD` object stays available for compatibility but
is not used for PSK31 character gating.

## Verified tests

- **After correction, 194/194 characters decoded on the actual
  streaming path** with squelch enabled.
- **560/560 clean characters** decoded through 48 kHz streaming
  with squelch on.
- **77/77 characters at 5 dB synthetic white-Gaussian-noise SNR**
  in streaming mode.
- **20 s high-power Gaussian noise-only** produced zero decoded
  characters in the tested seeded realization. This is not a
  general false-positive-rate estimate.
- External independently generated, known-text WAV
  `dog31.wav` (Scott Harden): **62/62** exactly recovered, 0% CER,
  with 1 kHz tuning. Source:
  https://swharden.com/blog/2022-10-16-psk31-synthesis/
- Synthetic 77-character audio with +2 Hz carrier offset: **77/77**
  with AFC disabled; no claim about larger offsets or drift.
- Original AFC default, phase-outlier gating, continuous state, and
  diagnostics unit tests remain green.

The test code is `tests/benchmark_psk31.py` (including direct/streaming
squelch crossover), `tests/test_psk31_squelch.py`,
`tests/test_psk31_pydigi.py`, and the GitHub Actions
`psk31-audio-audit.yml`.

## Real on-air BPSK31 evaluation

Additional sample: Wikimedia Commons
[BPSK31 DEMO.wav](https://commons.wikimedia.org/wiki/File:BPSK31_DEMO.wav)
(192 seconds on 20 m, strong ionospheric fading, CC0). The
`tests/benchmark_psk31_onair.py` script examines carrier-frequency
candidates and prints decoded excerpts with squelch on and off.
The source has **no independent transmitted-text transcript**;
therefore any recovered text is illustrative only. It cannot support
a quantitative CER claim, and we must not infer accuracy from the
number of plausible letters. The previously published NO-84/PSAT
sample URL currently returns HTTP 404 from GitHub Actions.

## Release caveats

This is a staged draft feature, not a production release.
The constellation metric may remain high for a narrowband interfering
carrier, and behavior across deep fades, drifting frequencies and
closely spaced PSK31 stations has not been quantitatively validated.
In particular, phase-quality hysteresis must not be described as a
calibrated DCD sensitivity or SNR estimate.

The existing 80-character in-window caution notes remain conservative
until longer independently recorded QSOs are compared with a
reference decoder and a ground-truth transcript.
