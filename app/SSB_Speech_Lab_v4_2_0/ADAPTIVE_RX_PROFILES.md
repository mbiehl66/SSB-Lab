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
