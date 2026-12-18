# Regularized Wiener and MVDR follow-up — 2026-12-18

Completed locally: 60 unique paired case-method observations, 45 fresh ASR calls and 15 cached reference transcripts verified by exact ASR input waveform hash, source hash and reference. Three reused speakers (5105,7021,3729), 68 reference words at each of five SNR anchors. Reconstructed 8 kHz FFT256/hop64 baseline, not exact production or stock IC-7300. Stationary bandlimited Gaussian noise, seed 20261216+speaker, 10 s prehistory, matched scored-interval SNR. All added configurations fixed across SNR; only original dial exponents vary. Centered STFT, past-only extra taps. Original Whisper checkpoint/tokenizer hashes verified. Faster-Whisper 1.2.1, CT2 4.8.5 CPU int8 beam2 temp0 no VAD/previous text, unsupported cp312 wheel on Python 3.13.5 with version patch and thread-state shim. Resumed after repeated short timeouts, all 60 unique rows verified. No independent validation, hardware timing, real RF/QSB or quiet-tail test. No production changes.

Three-frame lags 0/16/32 ms. Estimated noise PSD times analytic Hann overlap correlation (white-noise approximation). Regularized Wiener: 64 ms EWMA covariance, diagonal load 20% mean mixture power, estimated speech crosscovariance from mixture minus noise. MVDR: 24 ms EWMA, estimated speech steering, confidence shrinkage, diagonal load 35% noise PSD, unit response to estimated steering before scalar gain, clipping and blending; final candidate not strictly distortionless. Both fixed 50% blend with reference, current coefficient bounded, past coefficient sum capped. Transient guard: up to 15% interpolation toward unity based on high-band transient and local excess power. Thresholds engineering choices, not optimized. Candidate estimation uses mixture only; separate clean speech/noise components used for acoustic diagnostics. High-frequency proxy: clean STFT frames with >50% 300–3100 Hz energy in 1800–3100 Hz and energy >.001 of peak; compute within high band. Not phoneme-specific, not identical to earlier interim diagnostic.

Weighted WRR weights .1/.325/.325/.2/.05 at -10/-5/0/+5/+10. WRR excludes insertions, WER includes. Weighted results:
```csv
method,WRR,WER,noise_att,speech_att,snr_gain,high_band_att,high_band_out_snr
base,61.433824,48.014706,12.863747,2.831215,10.032531,5.189576,5.991906
gain_guard,57.610294,81.875000,12.758228,2.819039,9.939189,4.830400,5.990090
mvdr_short,63.308824,55.735294,13.473734,2.577999,10.895735,5.017314,6.471719
wiener_reg,62.316176,67.095588,10.521764,2.664846,7.856918,4.541215,3.670364
```
Recovered words / insertions, N=68 per cell:
```csv
snr,base,wiener_reg,mvdr_short,gain_guard
-10,6/7,5/161,4/95,1/221
-5,29/13,28/5,31/6,25/10
0,50/4,53/7,53/4,48/4
5,62/1,62/0,61/1,61/1
10,62/0,63/0,63/0,63/0
```
MVDR gains 1.875 pp weighted WRR and .8632 dB SNR gain; weighted high-band output SNR +.480 dB. At -10 insertions increase from 7 to 95, weighted WER worsens from 48.015 to 55.735. Do not promote. Reject present Wiener and transient guard. Independent validation and continuous confidence limiting rather than SNR switching are next. Exact source, raw observations, summary CSV, prior waveform cache, logs and report saved in conversation archive nr_wiener_regularized.zip and local Git bundle (commit ffacb6d2d1eb323755a765623c24a8fa2dc44d1a). GitHub records summary only; source and raw outputs in local bundle.