# Furnace 1: phase prediction diagnostic

Original Furnace 1 WAV, 48 kHz stereo, averaged to mono, first/last 100 ms removed. Zero-phase fourth-order Butterworth bandpass in each of 250–800, 800–1600 and 1600–2950 Hz, squared and resampled to 2 kHz. For each nominal 17.33, 137.45 and 274.90 Hz modulation frequency, search +/-0.5 Hz at 0.005 Hz increments, maximizing the magnitude of the Fourier projection of demeaned envelope power over 0.15–2.85 seconds. Fit constant plus sine/cosine by least squares in that interval only. Evaluate correlation and R2 relative to held-out mean over 3–17.5 seconds, no phase refit. Independent single-frequency regressions, not a joint model. Offline diagnostic, not a deployed filter. 

| Band Hz | Nominal Hz | Fit Hz | Training modulation amplitude/mean | Held-out correlation | Held-out R2 |
|---|---:|---:|---:|---:|---:|
|250–800|17.33|16.830|.076802|-.006780|-.004216|
|250–800|137.45|137.385|.167208|.047864|-.001469|
|250–800|274.90|274.795|.139168|.057146|.001059|
|800–1600|17.33|17.370|.339988|.141287|-.054705|
|800–1600|137.45|137.385|.142968|.088388|-.043915|
|800–1600|274.90|274.795|.064214|.015056|-.051814|
|1600–2950|17.33|17.370|.192775|.154406|.021609|
|1600–2950|137.45|137.450|.085208|-.018399|-.007764|
|1600–2950|274.90|274.810|.252838|.009665|-.030570|

Fixed-phase extrapolation is weak (max held-out R2 2.16%). This does not rule out adaptive phase tracking. Timing benchmark attempt exceeded execution limit, no measured CPU speedup; stable ordering uses same FFT/hop and notch count, adds ordering operation; coefficient ramp adds interpolation. A slower FFT search could reduce detector cost but is unvalidated. No new WRR test completed, no production changes.
