# SSB Lab combined comb attenuation test

Baseline was the app at 0a4fcfd37be9abfd78dc568750d40cdf072ee563. The candidate limits the estimated steady-state combined solar/furnace cascade response at sampled notch centers and shoulders to 18 dB at full strength. A 24 dB candidate was also screened. Single-comb operation and manual switches remain unchanged. The limit is not a guarantee for time-varying filter states or for other processing stages.

The replay uses the actual app front-end, trackers and UI notch selection, with simulated Web Audio analyser timing. Audio was scored with the supplied local Faster-Whisper model. WRR is H/N pooled within SNR and weighted at -15/-10/-5/0/+5/+10 dB by .05/.10/.30/.30/.20/.05. The source is one recording each of furnace and solar noise, mixed at equal RMS before scaling to the target SNR. The screen used eight speakers and the confirmation used seven different speakers. Intervals are paired speaker-cluster percentile bootstrap intervals with 10,000 draws. They do not account for new noise recordings or ASR errors.

| Set | Input | Current | 18 dB | 24 dB |
|---|---:|---:|---:|---:|
| Screen | 50.71% | 43.55% | 47.30% | 47.10% |
| Confirmation | 49.27% | 42.15% | 47.23% | — |

Confirmation 18 dB minus current was +5.07 pp, 95% CI +2.16 to +8.11. Against input it was -2.04 pp, CI -5.40 to +1.05. The screen selected the 18 dB candidate for confirmation. Results do not demonstrate that filtering exceeds input or that speech is always preserved. Live browser and radio listening remain unverified.

## Reproduction

From a workspace root, extract the app directory from the baseline commit into `currentapp` (the contents of `app/SSB_Speech_Lab_v4_2_0`). Copy this experiment directory to `currentexperiment`. Put the supplied SSB LibriSpeech FLAC archives in `project_sources`, and extract the supplied wisper.zip to `model`. Extract `recordings/Furnace Noise 1.mp4` and `recordings/Solar noise 2a.mp4` from the supplied HF evaluation recordings archive. Install NumPy, SciPy, soundfile and faster-whisper 1.2.1. Node, ffmpeg, a C compiler and libfftw3 are required.

```sh
cc -O3 -shared -fPIC currentexperiment/fastfft.c -o currentexperiment/fastfft.node -l:libfftw3.so.3 -lm
python currentexperiment/prepare.py
python currentexperiment/run.py
python currentexperiment/summarize.py
python currentexperiment/run.py --confirm
python currentexperiment/summarize_confirm.py
```

The runtime change is in the app's interface file. The experiment copies are generated from the baseline. Per-clip transcripts, counts, hashes, weighted summaries and paired intervals are in the results and confirm directories.
