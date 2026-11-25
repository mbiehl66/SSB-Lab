# Experimental automatic voice receive profiles

The operator selects Conventional or DPDFNet (or existing Off for A/B).
Enable **Automatic receive profiles (experimental)** to allow the host to select
interference, suppression and VAD policy without selecting a different engine.
The host remembers the checkbox in local storage. Uncheck it to return to stored manual settings. Digital modes are excluded.

- Raw AF temporal quiet-frame estimator, not the processed S/N meter. 10-second
  history, at least four seconds before an estimate, 2-second profile dwell and a 2 dB transition deadband.
  This is an uncalibrated speech-excess proxy, not known mixture SNR.
- Furnace: Phase 26 evidence gate, 40 confirmation scans, 250 release-hold scans,
  unrestricted original notches, protected below 800 Hz, strength 0.70.
  Furnace 2a failed acquisition in previous offline experiments; unknown noise
  deliberately does not trigger the furnace filter. No furnace notch before
  DPDFNet given the measured adverse interaction on Furnace 3 (8 kHz model).
- Solar: experimental fast60 from phase 25, confirmed lock/hold only, no solo
  fallback; existing manual tracker remains baseline. Blanker: conservative
  sparse-peak heuristic, classic defaults, two positive observations and hold.
  Neither automatic blanker classifier nor integrated timing is validated.
- CF furnace spectral-only 70% is a VAD-derived candidate for very weak signals;
  milder 50/30% and bypass at estimated very strong SNR are provisional.
  Diffuse mask-only settings are provisional; diffuse is not proof of Gaussian
  noise. Unknown noise falls back to lighter existing ladder settings.
  Solar CF strengths are provisional. All tables are in adaptive_rx.js.
- DPDF wet 95% reference; 90/80% above estimated +5/+12 dB are provisional,
  not equivalent to the earlier offline attenuation-cap experiments.
- CNN-GRU current guarded VAD settings (40/120/300 ms, threshold 0.5); no hard
  time gate and no automatic model or threshold churn. Contest retains its
  existing baseline output detector. The long buffered VAD experiment does not
  establish low-latency settings; do not add a one-second audio delay.
- Manual and digital settings are preserved; host owns the automatic controller.
  Existing Off remains a bypass choice.

This branch is a browser-host integration prototype, not a production promotion.
Policy unit checks exercise engine preservation, range guards, DPDF/furnace
separation, dwell, impulse expiry, reset, estimator and stationary furnace
controls. Live browser, LAN, capture timing, noise classification, calibrated
SNR, VAD and full-chain WRR/WER/deletions and listening require validation.
No measured performance claim for this integrated controller. The independent
headless radio-server branch is not changed.

Run: `node tests/test_adaptive_rx.js` from the application directory.

Additional host-bridge checks: `node tests/test_adaptive_rx_bridge.js`.


## Input SNR calibration pilot (guarded stable reference)

Separate unsmoothed 16384-point raw-AF analyser, 100 ms scans, 4 s stable
reference (8 half-second power blocks), 2 s mean speech-excess power, 30 s
reference expiration, spectral-shape guard for uniform increases, abstention.
Resets on source, band, IF and tuning changes or scan gaps. Uncertain SNR
immediately returns to unknown profile. The output display remains the legacy
spectral estimate for listening; it never controls processing. Host mirrors both.

Python development replay: 324 mixtures, six reused LibriSpeech utterances,
six noise recordings, nine SNR levels -10 to +15 dB, 10 s noise preroll,
36 noise-only controls. Local truth: 2 s in-band speech/noise energy ratio
from separately known components. Legacy MAE 13.43 dB at 100% coverage;
prior temporal prototype 1.73 dB at 84.2%; stable reference .44 dB at 70.8%;
final guarded reference .44 dB at 70.7%. Guarded noise-only false >=-5 dB
0% in controls. Conditional errors must be interpreted with coverage.
F2 0% coverage, solar1 45.3%, F1 93.9%, F3 95.1%, Gaussian 97.3%, solar2
92.8%. Cold-start without noise preroll: no readings across 324 mixtures.
Uniform +6/+12 dB noise steps: original stable reference false >=-5 dB
75% post-step frames; final guard 0%/2.1% (excluding initial two seconds).
Negative steps no false >=-5 dB. Reused material, short Solar2 repeated.
JS port passed synthetic checks, not exact audio parity or live Web Audio
tests. Not validated for QSB, AGC, continuous speech or noise-type changes.
Output meter has NOT been calibrated under nonlinear suppression; do not
subtract these estimates to claim true SNR improvement.
Run: node tests/test_snr_meter.js.

## Raw VAD short-reference candidate

Automatic voice mode (not contest or digital) now starts a separate raw-AF
100 ms tap and independent CNN-GRU session. Spectrum and probability share
exact packet-end sample timestamps, no output/gain VAD feedback. A 1 s stable
reference may be acquired with 1.3 s of contiguous raw probabilities <= .50,
only if no stable reference exists. The original analyzer estimator wins
whenever it has a numeric estimate. Only a fresh VAD-acquired estimate may
fill its missing value. No output audio is delayed by the analysis tap.
On gaps, backlog, late responses, unavailable model or tuning/mode changes,
discard analysis state and fall back to the original estimate. This is an
experimental branch integration, not live-load validated; second VAD session
adds compute and may miss short pauses during model startup. Run
node tests/test_raw_snr_vad.js. Frequency-dependent temporal quantile variants
were rejected for large errors and noise-only false positives.


## Output meter: independent speaker-feed contrast

The previous lower-quartile output indicator is replaced by a temporal
speech/background contrast estimator. It samples a separate unsmoothed
16384-point analyser connected after the final limiter and before mute,
so it is independent of CF/DPDFNet selection, enhancement bypass, blanker,
bandpass, notches and output VAD enablement. It measures the signal actually
sent to the speaker, not the earlier processed spectrum. It never drives
the automatic controller.

The output meter independently learns a four-second stable background
reference, uses two-second mean excess power, and abstains when unreliable.
The background reference is shown separately as approximate in-band RMS dBFS
(Blackman-window power normalization). This can aid comparisons during pauses.
It resets on source/tuning/IF/band/engine/effective filter or output gain
configuration changes, and allows a short settling period for buffered audio.
Continuous tracking of individual notch frequencies does not invalidate the
reference at every scan. The reference expires after 30 s without refresh.
Changing suppression during an ongoing transmission may leave the readout
unavailable until the next pause. A dash is not zero SNR.

This is a speech/background contrast estimate, not ground-truth SNR or
intelligibility under nonlinear processing. DPDFNet may suppress background
in pauses more strongly than interference during speech. Gain restoration and
limiting also affect contrast. Do not subtract the input and output values
to assert true SNR improvement. Offline pilot uses representative band/notch
filters, not full tracker or speaker-level restoration validation. The
output tap and lifecycle need live browser verification. Run:
node tests/test_output_contrast_meter.js.

## CF gain-aware Output SNR (advisory)

Standard 2048-point 48 kHz ungated CF now estimates residual noise from an independent four-second pre-CF PSD (CV .09, block ratio <=1.35, 30 s expiry), exact scalar/complex delayed Wiener coefficients and covariance, averaged two seconds. Predicted residual noise is multiplied by 1.15; separate pre-CF temporal estimate must be >= -12 dB. No VAD dependency. Final speaker-feed temporal estimate remains fallback, including bypass, DPDFNet, contest and time-gated CF. The gain-aware estimate is before gain restoration/limiter; tooltip identifies method. Background dBFS remains speaker-feed based. No input-controller feedback. Epoch and freshness guard stale estimates. Modular source and regenerated worklet. Synthetic scalar equation and 1260 exact overlap-add frame comparisons passed; no live CPU/load, exact benchmark replay or end-to-end browser validation. See experiments/output-snr-cf-gain-aware-20261125/REPORT.md. Run node tests/test_cf_gain_snr.js.

## Display time constants (2026-11-25)

Input SNR display uses 500 ms linear-power EWMA at existing 100 ms scans, including raw-VAD acquisition; controller still reads 2 s rolling snr, not displaySnr. Output uses 250 ms EWMA, separate 50 ms timer, and CF per-hop updates with ~53 ms telemetry. Pre-CF corroboration, temporal 100 ms reference/guard cadence, reference stability thresholds and expiry, CF 2 s guard, and profile dwell unchanged. CF requires >95% EWMA valid reference history. Reference reset clears display history. Labels unchanged. Input display sampled at 100 ms rather than pilot 50 ms; live scheduling and CPU load unverified. See experiments/snr-display-speed-20261125/REPORT.md.
