# IC-7300 common filter audit

Reviewed 24 December 2026 against SSB Lab main aefbe6f80bf83cbfb28462d2d3892d2422351447 and the radio candidate on [software/ic7300-nr-mvdr](https://github.com/mbiehl66/SSB-Lab/commit/1511f2714fa371e8c4ceddabaf5dadc12956242c).

## Routing and controls

The conventional receive path runs the common front end before the spectral processor. The front end applies blanking, bandpass and the notch bank. The conventional processor then runs the enabled spectral stage. The output worklet applies the optional time gate and manual gain in fixed SSB mode, followed by peak protection and the final band limit. The blue spectrum reads the raw demodulated source. The green spectrum reads output port 1 before listener gain and limiting.

The application has a 1–10 spectral control. Its hybrid option interpolates the radio's 15 exponent anchors across the app dial. App levels 5 and 6 straddle the radio level 8, labelled 0 dB. The hybrid option keeps the spectral path at levels 1–5 and increases its outer MVDR blend at 6–10. The radio C candidate instead uses the fixed internal 50% blend at every active radio level. The app's hybrid checkbox remains opt-in. No automatic SNR selection was added.

The app processes 48 kHz audio with 2048-sample FFTs or 1024 in low-latency mode. The radio candidate uses 8 kHz, FFT256 and hop64. Matching the exponent table does not establish waveform or WRR parity across these geometries. The app merges comb detections into a depth-sorted bank capped at 48, so it does not guarantee furnace-before-solar ordering. The experimental fixed solar bank and furnace variants have not been promoted by this correction.

## Correction and verification

The app's hybrid exponent table still contained the earlier calibration. It now uses the curvature-regularized radio table. The generated live worklet was rebuilt and the UI description corrected. No change was made to the hybrid blend schedule, output gain, comb ordering or radio C source.

Run `node app/SSB_Speech_Lab_v4_2_0/tests/ic7300_mvdr_calibration.test.cjs` for the 15 anchor and 10 blend checks and C-generated checkpoints. The checkpoints use the C source at the pinned software commit above. A separate local comparison of 140 synthetic frames at radio levels 1, 8 and 15 using identical 8 kHz FFT geometry gave relative RMS errors of 1.23e-7, 1.76e-7 and 1.95e-7 respectively. These tests exercise the isolated kernel and do not measure intelligibility. Existing worklet build, routing, and strict C unit checks also passed. Live radio, target DSP timing and new weighted WRR remain unmeasured for this correction.
