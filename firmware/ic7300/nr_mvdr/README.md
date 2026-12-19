# IC-7300 MVDR NR replacement kernel (candidate)

Portable C99 FFT-bin implementation of the reconstructed spectral reference plus the fixed 50% three-frame MVDR-derived correction. All 15 manual settings use the same algorithm; only the spectral exponent varies. Level 0 is an exact coefficient bypass, with mixture state maintained. Caller supplies 8 kHz periodic Hann FFT256, hop64, normalized by 128, and overlap-add synthesis. No additional FFTs, lookahead, dynamic allocation or inference runtime. The input must be finite, scaled as the research STFT. State is 12,400 bytes on the test host, excluding FFT and caller buffers. Frame counter is uint32_t; reset at a safe boundary before wrap. Reset on stream discontinuity.

This is **software source, not a radio firmware image**. No verified IC-7300 DSP hook, target compiler/ABI test, execution budget, or actual radio installation is available. The previous production candidate's exact implementation has not been recovered; this kernel reproduces the reconstructed reference used in the robustness experiments. The final clipped/blended MVDR-derived correction is not strictly distortionless. The 15-level fixed-input attenuation grid had no reversals on 31 complete paired conditions; this is not a proof for arbitrary input or dynamic switching. All five weighted SNR anchors underwent WRR evaluation; intermediate dial positions were checked acoustically only. Do not flash or merge as a production firmware update without resolving these issues.

Build and test on a host:
```sh
cc -std=c99 -O3 -Wall -Wextra -Werror nr_mvdr.c test_nr_mvdr.c -lm -o test_nr_mvdr
./test_nr_mvdr
```
Host checks: 43,956 frames on 18 clip/condition/level combinations, maximum relative RMS spectral error 2.111e-7 and maximum absolute complex coefficient error 4.497e-8 against Python; separate unit test checks dynamic dial finite output, exact level-zero bypass, in-place parity, invalid level state preservation, silence. No new WRR was measured on C output. Research code, observations and reproducibility are archived separately in the experimental Git branch/local bundle.
