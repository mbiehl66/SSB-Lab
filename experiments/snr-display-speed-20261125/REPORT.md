# SNR display responsiveness pilot (2026-11-25)

54 cases: 36 speech mixtures (two reused speakers, six noises, -10/-5/0 dB before fading, 8s noise preroll, up to 5s speech, imposed -12 dB fade from 1.5–2.2s into speech), 18 noise-only controls (stationary/+6/+12 dB step at 8s). Three paths per case: input/bypass (raw with front off; pre-CF after classic blanking and representative fixed band/notches with front on); actual instrumented CF with frozen scalar and complex Wiener coefficients propagated to separate components; uploaded 8 kHz DPDFNet-2 checkpoint, aligned offline 95% wet. CF level4 front off, noise-specific mask70/spectral70 front on. Speaker and CF profile confounded with front condition. 162 path replays, 810 unique trial-method rows, 3202 eligible speech and 2520 control observations per path/method. Scored speech from onset where 250ms local true SNR >= -20 dB, controls 1s after step. Correlated observations, reused materials, not independent validation.

Compare existing 2s rolling linear-power mean (100ms temporal scans) with EWMA 100/250/350/500ms (50ms sample interval; CF 10.67ms frame updates). Existing 4s reference learning and 2s uniform-change guard retained; CF corroboration unchanged 2s pre-CF estimate >= -12 dB, noise correction 1.15. EWMA CF requires >95% weighted valid reference history; boxcar requires complete 2s reference. Separated output components provide SNR truth for input/CF, with corresponding smoothing; DPDF truth is pause-reference contrast only. No VAD-assisted acquisition, live browser, production tracker, final gain restoration/limiter, or runtime fallback switching tested.

| Method | Input/bypass MAE dB / availability % | CF MAE / availability | DPDF contrast MAE / availability |
|---|---:|---:|---:|
| 2s | .53 / 57.34 | 1.52 / 52.06 | .26 / 63.30 |
| 100ms | 1.51 / 53.72 | 4.55 / 47.16 | .16 / 62.93 |
| 250ms | 1.02 / 57.43 | 2.78 / 49.97 | .12 / 63.43 |
| 350ms | .87 / 58.53 | 2.34 / 50.66 | .12 / 63.43 |
| 500ms | .76 / 59.28 | 2.01 / 51.41 | .12 / 63.43 |

False SNR >= -5dB in controls (same order): input/bypass 1.98/2.06/1.98/1.98/1.98%; CF 2.34/2.38/2.34/2.34/2.34%; DPDF 12.02/11.94/12.10/12.18/12.10%. Mean absolute successive CF estimation-error difference .27/2.35/1.02/.73/.52 dB (baseline held at 100ms vs fast 50ms). Common 250ms truth MAE input/bypass 2.92/2.06/1.02/1.19/1.57; CF 3.62/4.19/2.78/2.52/2.56. Conditional accuracy depends on availability and time scale. DPDF contrast accuracy does not establish true SNR accuracy.

Calculated linear-power step response including trailing FFT squared window and four arrival phases, not device latency: input/temporal 50%/90% ms baseline 1162/1962, EW100 244/406, EW250 344/756, EW350 419/981, EW500 519/1319. CF baseline 1071/1924, EW100 111/271, EW250 217/617, EW350 271/857, EW500 377/1177. CF fast candidate telemetry ~53ms (currently ~213ms). 16384 FFT aperture contributes ~171ms mean delay.

Decision: 250ms EWMA for both advisory displays, 50ms refresh candidate, unchanged 2s controller and noise learning; optional 100ms for fast visual inspection but CF substantially noisier. 350ms alternative for stability. No runtime changes. Full scripts and CSVs preserved in SSB_SNR_meter_speed_test.zip conversation artifact.
