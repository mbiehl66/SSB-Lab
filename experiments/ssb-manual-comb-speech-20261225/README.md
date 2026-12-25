# Manual solar and furnace combs

The app now uses the earlier solar and furnace trackers without the distinct-source confirmation gates. The two manual switches control whether their combs can apply. The trackers still estimate notch frequencies and widths from the spectrum. Both switches remain independent.

The existing combined notch bank was retained. Several changes to notch depth, width and overlap handling were tested. A per-notch adaptive depth experiment was also tested. None demonstrated a reliable improvement over the ungated bank on separate speakers.

## Final comparison

Eight speakers, six SNRs and the supplied Furnace Noise 1 and Solar Noise 2 recordings mixed with speech. The SNR weights were 0.05, 0.10, 0.30, 0.30, 0.20 and 0.05 for −15, −10, −5, 0, +5 and +10 dB. The same ASR and scoring procedure was used for all methods.

| Method | Weighted WRR |
|---|---:|
| Input | 56.90% |
| Previous gated combs | 53.04% |
| Manual ungated combs | 55.25% |
| Experimental adaptive furnace depth | 52.66% |

Ungated minus gated was +2.22 percentage points, with a paired speaker bootstrap 95% interval of −2.89 to +8.13. The sample does not establish a reliable improvement. The ungated result remained below input. Only one pair of noise recordings was used, so the result does not establish general performance on other interference.

The preceding `finalcheck` experiment used the same eight speakers and compared the ungated bank with narrowed notches and each comb alone. Solar alone scored 55.82%, furnace alone 51.23%, and the narrowed combined candidate 53.10%. No candidate was promoted.

## Experimental record

The first four pilots tested notch width, depth, cross-comb overlap and adaptive attenuation. The first three pilots used six speakers at −5 and 0 dB. Holdout and confirmation runs used six SNRs and separate speakers. Each results directory contains per-clip counts, transcripts and audio hashes in `counts.csv` and summary scores in `summary.csv`. The final comparison also includes paired intervals.

The previous gated app is at commit `54b4300b068c5ee0b5947f57fce1dd5a0f5770de`. The ungated app is at commit `65c8e278f71a49ce83d98c0ba0724ee9484cf869`. The source videos are in the [previous experiment](https://github.com/mbiehl66/SSB-Lab/tree/b6b84e3c16843deea0109953ae951db95284baa7/experiments/ssb-distinct-noise-gates-20261225/sources). The speech archives and ASR model were supplied separately.

## Reproduction

Run from a workspace containing `project_sources` with the supplied SSB LibriSpeech archives and the two source videos named `13-Furnace-Noise-1.mp4` and `15-Solar-noise-2a.mp4`. Put the ASR model bundle in `work/model`. Extract the app at the ungated commit into `work/app` and at the gated commit into `work/gated`. Copy the files in `repro` into `work/experiment`. The Python environment needs faster-whisper 1.2.1, NumPy, SciPy and soundfile. Node and ffmpeg are required.

On Linux with FFTW installed, build the optional acceleration module using `cc -O3 -shared -fPIC work/experiment/fastfft.c -o work/experiment/fastfft.node -l:libfftw3.so.3 -lm`.

Run `python work/experiment/make_variants.py` and `python work/experiment/make_adaptive.py` to generate experimental app copies. Run `python work/experiment/reproduce.py final2` in the ASR environment for the final comparison. Other phase names are listed in the script. The original runner is retained as `evaluate.py`. Checkpoints allow interrupted runs to resume. The detector-only gates were removed in the app. The experimental adaptive code is not deployed.
