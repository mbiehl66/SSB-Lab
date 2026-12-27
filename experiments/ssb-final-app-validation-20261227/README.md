# SSB Lab final app replay — 2026-12-27

## Scope

Offline replay of the SSB Lab application at main commit `64e63a7115d350f505f9f9644653f734bae6cba3`. No application source was changed. This is an app evaluation only. It does not evaluate radio firmware.

Eight distinct LibriSpeech speakers were selected from the provided test/dev FLAC archives using the existing deterministic selector and its exclusion list. Each passage was tested at −15, −10, −5, 0, +5 and +10 dB with furnace, solar, mixed and band-limited Gaussian noise. The same waveform was used for all methods within each case. There are 192 cases and 1,152 scored outputs.

## Results

| Noise | Bypass WRR | Solar only | Furnace only | Both | Spectral only | Both + spectral |
|---|---:|---:|---:|---:|---:|---:|
| Furnace | 53.60% | 49.39% | 45.86% | 47.32% | 48.28% | 48.47% |
| Solar | 52.90% | 51.85% | 47.29% | 49.97% | 49.65% | 49.78% |
| Mixed | 51.97% | 45.99% | 45.48% | 45.70% | 46.18% | 44.04% |
| Gaussian | 37.29% | 35.19% | 34.71% | 34.71% | 36.15% | 35.35% |

For mixed noise, both minus bypass was −6.27 percentage points (paired speaker-bootstrap 95% interval −10.82 to −2.33). Both plus spectral minus spectral alone was −2.13 points (−6.11 to +2.30). Solar alone on solar noise was −1.05 points (−6.50 to +3.97). Furnace alone on furnace noise was −7.74 points (−12.85 to −3.50). These data do not establish improved intelligibility. Listening comfort was not measured.

## Method

WRR is correctly recognized reference words divided by reference words, pooled within each SNR. The weighted average uses 0.05, 0.10, 0.30, 0.30, 0.20, 0.05 in ascending SNR order. WER includes insertions and is reported separately. No clips were excluded. The paired percentile bootstrap resamples eight speakers jointly across SNRs, 10,000 times. Noise recordings are reused across speakers and do not provide independent source replication.

The renderer runs the committed front-end worklet and manual comb trackers in a Node VM. It approximates Web Audio analysers using Blackman FFTs and smoothing. The spectral stage runs the committed live worklet at level 3, normal latency, with the front-end stages disabled to avoid double processing. The fixed 250–2950 Hz replay band is narrower than the app's default. Spectral output is delay aligned. Output RMS/ALC, limiter, neural DPDF inference and physical radio/audio devices were not evaluated. These results do not establish full live-app performance or DPDF performance.

Faster-Whisper 1.2.1, CPU int8, beam 2, English transcription, no timestamps, maximum 64 generated tokens, fixed supplied local model. The replay uses the project ASR scoring normalization. Input and output hashes, transcripts, hypotheses and S/D/I counts are in `results/counts.csv`. Per-SNR and weighted results and paired intervals are in `results/anchors.csv`, `results/summary.csv` and `results/paired.csv`.

## Reproduction

Use Python 3.12, Node, ffmpeg, FFTW and a C compiler. Place the supplied source archives and videos in `project_sources/` using the names in `sources.json`. Extract the supplied `wisper.zip` into `validation/model/` and install faster-whisper 1.2.1, NumPy, SciPy and soundfile in a Python environment. Place the app source at `validation/app/` by copying `app/SSB_Speech_Lab_v4_2_0/` from the pinned commit. Copy the files in this experiment's `repro/` directory to `validation/repro/`.

```sh
cc -O3 -shared -fPIC validation/repro/fastfft.c -o validation/repro/fastfft.node -l:libfftw3.so.3 -lm
python3 validation/app/build_worklets.py --check
node --test validation/app/tests/*.test.cjs
python3 validation/repro/final.py
```

The runner checkpoints cases under `validation/results/checkpoints/` and resumes from them. Remove or relocate checkpoints before a fresh run with changed inputs or code. The committed counts are the complete scored outputs. Checkpoints and local environments are not required to reproduce them.

## Regression checks

All nine app JavaScript test cases passed and all five generated worklets were current. The optional real Chromium smoke test could not start because the installed launcher had no Chromium executable. Live device testing remains outstanding. No production change was made.
