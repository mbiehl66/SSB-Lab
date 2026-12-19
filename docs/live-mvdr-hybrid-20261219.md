# Smooth hybrid spectral/MVDR candidate — 2026-12-19

Calibration: levels 1–5 spectral only; levels 6–10 outer MVDR contribution 10/35/60/80/100%. Level 5 is the 0 dB SNR reference, with the tested legacy spectral setting unchanged; not a new optimization of all spectral parameters. Fixed 50% internal MVDR blend remains unchanged. The two estimators receive the same FFT, maintain independent warm state and blend complex coefficients before the existing IFFT. A 50 ms exponential smoothing time constant ramps the outer blend when the dial moves. No extra FFT, lookahead or auto-SNR switching. Candidate remains opt-in for comparison; legacy and DPDF paths unchanged. Both estimators run while candidate enabled, including levels 1–5; additional CPU work, no full-device timing measured. The default 95% wet mix is separate.

Calibration used 136 development ASR observations, 16 fixed-input acoustic sweeps at 48 kHz in both normal/contest FFT sizes, and 88 independent-speaker validation observations. 171 monotonic candidate weight combinations evaluated; 18 had positive adjacent attenuation steps and worst step <=3 dB. Among those, the chosen curve had the highest development score (tie-break smallest max step). Max measured pause attenuation step 2.576 dB versus 8.45 dB with abrupt transition; min 0.122 dB; no reversal in measured speech-interval total attenuation. Validation 32.056% spectral vs 33.191% hybrid weighted WRR; +0.890 dB pause attenuation and +1.068 dB SI-SDR. Two validation speakers, synthetic noise, descriptive only, not formal statistical noninferiority. See experimental records for method and limitations. Full worklet synthetic regression passed in JS execution environment at 44.1/48 kHz, both FFT sizes, all ten dial positions, spectral-only parity, bypass, silence, tone and state/temporal smoothing. No browser/hardware benchmark or DPDF comparison.

Regression output:
```json
[
  {
    "fs": 44100,
    "low": false,
    "noise": [
      0.346136086891659,
      0.3758210780294098,
      0.40201803549547677,
      0.41505132332484934,
      0.47319287962900997,
      1.337182512760755,
      3.648556099046446,
      6.753621525225984,
      10.358968515806023,
      16.40427405080218
    ],
    "retainedTone": 0.996669564847463,
    "bypassRms": 0,
    "latencyMs": 46
  },
  {
    "fs": 44100,
    "low": true,
    "noise": [
      0.971092313859303,
      1.05261660534709,
      1.1243732421184445,
      1.1600090501751148,
      1.3184822187828171,
      2.3932216186355877,
      4.826419242709999,
      7.9296708954059705,
      11.372089053840167,
      16.733952484269427
    ],
    "retainedTone": 0.9847896458314623,
    "bypassRms": 0,
    "latencyMs": 23
  },
  {
    "fs": 48000,
    "low": false,
    "noise": [
      0.3866042810124133,
      0.419816314173902,
      0.449127311250893,
      0.46371013439419134,
      0.5287638516963984,
      1.4092182559899125,
      3.734356830427786,
      6.846579230239989,
      10.451429990367028,
      16.48674040901031
    ],
    "retainedTone": 0.9959868474620035,
    "bypassRms": 0,
    "latencyMs": 43
  },
  {
    "fs": 48000,
    "low": true,
    "noise": [
      1.1066954062562016,
      1.199267522800108,
      1.2807053032520865,
      1.3211340539594882,
      1.5008024209712791,
      2.616703404952698,
      5.0674485142268475,
      8.16126660533532,
      11.558261530830158,
      16.749719153979427
    ],
    "retainedTone": 0.9819265174722167,
    "bypassRms": 0,
    "latencyMs": 21
  }
]
```
