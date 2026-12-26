# IC-7300 solar comb tracking, 25 December 2026

Experimental 8 kHz replay. No production or SSB Lab code was changed.

## Result

The fixed bank loses alignment after a tuning change. A two-scan relock reduced median measured relock delay to 0.50 s at each of two simulated changes, versus 0.60 s with three scans. It relocked within 2 s on 40/40 and 38/40 cases respectively. These are eight speakers at five SNRs, with repeated noise, not 40 independent tuning sessions. Latency is time to a logged lock within 1 Hz of the imposed offset, conditional on successful relock. It excludes the subsequent 150 ms fade.

| Method | Stationary WRR | Drift WRR | Retune WRR |
|---|---:|---:|---:|
| NR only | 43.88% | 46.73% | 45.98% |
| Fixed bank + NR | 49.15% | 46.36% | 32.34% |
| Three-scan reacquisition + NR | 49.15% | 45.65% | 41.75% |
| Gradual tracking + three-scan relock + NR | 49.88% | 48.29% | 42.11% |
| Tracking and per-tooth release + NR | 50.72% | 48.63% | 42.37% |
| Tracking and two-scan relock + NR | 49.88% | 48.31% | 43.48% |
| Explicit tune reset + three-scan acquisition + NR | 49.15% | 45.65% | 43.84% |

Fast relock minus fixed on retunes: +11.14 percentage points, 95% paired speaker bootstrap interval +7.41 to +15.12. Fast relock minus NR alone: -2.50 points, interval -6.46 to +1.00. Per-tooth release minus gradual tracking on retunes: +0.26 points, interval -1.04 to +1.55. No demonstrated need for per-tooth release. See all_summary.csv, all_contrasts.csv and latency.csv for exact results. These exploratory intervals are conditional on the tested source.

## Method

Eight LibriSpeech dev speakers, five SNR anchors (-10, -5, 0, +5, +10 dB), three conditions, seven methods. Weighted WRR pools H/N by anchor and uses weights .10/.325/.325/.20/.05. Insertions are reported separately. Faster-Whisper 1.2.1, CTranslate2 4.8.5, CPU int8, beam 2, temperature 0, no VAD or previous-text conditioning. Model SHA256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef. NR is the unchanged C kernel at level 8, FFT256/hop64.

The source solar2 recording has a stable measured offset over its 4.27 s duration. It was looped with crossfades. Drift and retunes were synthesized by analytic-signal frequency shifting. Retunes imposed +8 and then -11 Hz relative to the original at 10.812 and 12.912 s. Drift is a 2 Hz sinusoidal offset with an 8 s period. Thus the retune test represents controlled offset changes, with no claim of measured live tuning behavior. Solar1 and one speech-only clip gave no locks in the negative checks. Fixed-bank replay matched the original static bank with maximum sample error 0 on a separate test.

The detector uses FFT4096, scans every 100 ms, up to 60 notches of width 8 Hz, and three consistent scans for initial acquisition. Gradual tracking limits each update to 0.5 Hz per scan. Fast relock requires two consistent changed-offset scans. The optional release variant fades an individual tooth after eight unsupported scans. Explicit reset uses an idealized tune event and waits for a full post-event analysis window. No radio tuning-event interface, DSP timing or live firmware behavior has been verified. Relocking currently replaces the bank after confirmation; click-free crossfading between old and new banks needs testing.

## Reproduction

The common dsp.py, solar_detector.py, nr_mvdr.c, nr_mvdr.h and wrapper.c are in the [preceding 8 kHz experiment](https://github.com/mbiehl66/SSB-Lab/tree/f1572cff3b72153fd0b7fc0576e44b546f1cad8d/experiments/ic7300_combined_8k_20261224). Copy them into the local src directory alongside this experiment's Python files. Extract the authorized source archives locally. Place solar2.mp4 and solar1.mp4 in the parent of src and the extracted Whisper model files in its model directory. Place the LibriSpeech ZIP at project_sources/01-SSB_LibriSpeech_FLAC_part_04.zip one directory above that parent. Install the supplied Python 3.12 wheels for numpy, scipy, soundfile, numba and faster-whisper. ffmpeg and a C99 compiler are required.

From src, compile cc -std=c99 -O3 -Wall -Wextra -Werror -shared -fPIC nr_mvdr.c wrapper.c -lm -o nr.so. Run python run_tracking.py, python run_release.py, python run_fast.py and python analyze_all.py. Run python check_tracking.py for parity and negative controls. Raw counts, hashes and hypotheses are provided in the results CSV files. Audio and model binaries are excluded.
