# Oracle / temporal tracking / pitch pilot, 2026-12-16

75 completed local ASR observations (3 test speakers × 5 SNRs × 5 methods), 68 reference words per SNR. Speakers 5105 (5105-28241-0005, 23 words), 7021 (7021-85628-0012, 20), 3729 (3729-6852-0002, 25). Excluded eight recent comparison speakers; historical use of these three unknown. One noise realization per speaker, seed 20261216+speaker ID. 8 kHz, causal 300–3100 Hz bandpass, up to 10 s prehistory, Hann 256/hop64 centered STFT, bandlimited Gaussian noise. Input RMS SNR matched on scored interval. Reconstructed reference (NOT exact archived hybrid or latest limited512/gate): min of six trailing 1 s block PSD means; .85 power smoothing, 3-bin frequency average, sigmoid midpoint 4 dB slope 2, exponents 2.2/1.8/1.5/1.05/.8 for -10/-5/0/+5/+10; gain floor .1; smoothing .4 previous gain. Tracking integrates speech evidence over 48 ms, neighborhood max over 3 bins; confidence clipping (evidence-.35)/.45, adds .20 confidence*(1-gain) and subtracts .12*(1-confidence)*gain*clipped positive innovation. Pitch operates after reference spectral filter, 32 ms causal normalized correlation across lags 24..114 samples, lag penalty .0005*lag, strength .8*clip((corr-.45)/.35), bounded upward change .25/hop; weighted delay averaging. Oracle uses max(.1, |S|^2/(|S|^2+|N|^2)), clean/noise unavailable in real operation, diagnostic not formal upper bound. Same mixture-derived gains and pitch coefficients applied to speech/noise separately for acoustic metrics. No quiet-tail measurement, target hardware test, or QSB. No production changes.

Whisper base.en local CPU int8, beam2, temp0, no VAD/previous text, 16 kHz resampled output. Faster-Whisper 1.2.1, CT2 4.8.5 cp312 wheel on Python3.13.5 with unsupported literal pybind version-check patch and renamed thread-state shim; provisional within-run contrasts, not verified runtime. Model/tokenizer hashes 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef and 929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df. Run restarted after timeout and completed 75 unique rows; each SNR/method has three observations. No externally executed inference.

Weighted WRR (weights .10/.325/.325/.20/.05): raw 52.463%, base 61.434%, tracking 57.353%, pitch 53.162%, oracle 85.404%. Weighted WER respectively 57.537%,48.015%,68.456%,57.022%,15.368%. Weighted noise attenuation dB 0,12.864,12.557,13.903,13.673; speech attenuation 0,2.831,2.961,3.219,.894; component SNR gain 0,10.033,9.596,10.684,12.778. Tracking causes 130 insertions at -10, including 124 in one case. Pitch reduces noise but worsens WRR; reject both present configurations. Oracle gap 23.97 pp, strongest at low SNR. Next test frequency-dependent phase-coherent tracking/cepstral smoothing, then confidence-limited harmonic protection with finer pitch estimates and a fresh development sample. Small exploratory cohort; no significance claims; not directly comparable to prior experiment absolute scores.

Per-speaker recovered words and insertions, format recovered/insertions, method order raw, base, tracking, pitch, oracle.
```
speaker,snr,raw,base,tracking,pitch,oracle
5105,-10,3/24,1/7,1/6,4/6,15/0
5105,-5,8/9,13/12,10/10,10/10,19/0
5105,0,17/3,19/1,19/1,10/4,22/0
5105,5,21/0,22/0,22/0,21/0,23/0
5105,10,21/0,22/0,22/0,21/0,23/0
7021,-10,5/0,0/0,1/0,0/0,9/0
7021,-5,6/0,8/0,7/0,7/0,17/0
7021,0,12/0,16/0,15/0,17/0,16/0
7021,5,16/0,18/0,18/0,18/0,19/0
7021,10,19/0,18/0,18/0,18/0,18/0
3729,-10,3/5,5/0,1/124,2/0,14/2
3729,-5,4/0,8/1,6/0,7/1,20/1
3729,0,14/0,15/3,15/3,15/2,23/0
3729,5,21/0,22/1,21/0,16/4,23/0
3729,10,23/0,22/0,22/0,23/0,24/0
```
Full source, hashes, hypotheses and local Git archive delivered separately in conversation.
