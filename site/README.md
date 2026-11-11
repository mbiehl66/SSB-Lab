# SSB Speech Lab — research website

This is a static research exhibit summarizing the SSB Speech Lab project through **7 November 2026**. It includes methods, architecture diagrams, documented WER results, still screenshots from the actual v4.2.0 interface source, two **explicitly labelled offline bandscope replay** videos, and synchronized audio-only **MP4/AAC** A/B comparisons.

## Open the downloadable edition

Unzip the package. **Serve the folder over HTTP for synchronized audio playback.** The page has no external JavaScript or CSS dependencies. Modern browsers restrict Web Audio media decoding when opened directly with `file://`; start a local server in this directory with:

```sh
python3 -m http.server 8000
```

Then open `http://127.0.0.1:8000/`. The Web Audio player decodes the MP4/AAC files, starts all tracks on **one shared audio clock**, and crossfades the gains when you switch. Unlike independent HTML audio players, switching does not restart or seek any track. The source pair may have original encoder/delay offsets; therefore this is still a perceptual demonstration, not a formally verified sample-accurate null test. The raw-level view is the default; optional level-matching attenuates all paths to the quietest track's full-clip RMS.

## Data provenance, audio and video caveats

- `media/raw.mp4`, `cf.mp4`, `dpdf.mp4`: matching 24-second speech/noise mixture from a LibriSpeech `test-clean` narrator (sample `test_260_123286_0000`) and user-supplied `Solar noise 1a.mp4`. Signal passes once through a 300–3100 Hz receiver bandpass in the offline demonstration; the conventional branch calls the v4.2.0 offline `broadband_chain.py` for Wiener 5%, time-frequency mask 30% and spectral suppression 65%; DPDF branch uses the supplied authentic `dpdfnet2_8khz(1).onnx`. The DPDF output is aligned by the 40 ms project-measured nominal delay. These **are listening demonstrations, not the specific WER-scored benchmark audio**.
- `media/comb_raw.mp4`, `comb_notch.mp4`: **synthesized** periodic interference at 120 Hz line spacing over the same bandlimited speech with actual notch DSP, not the recorded solar-comb tracker; an illustrative fade activates the notches.
- `media/imp_raw.mp4`, `imp_classic.mp4`: deliberately added short synthetic clicks; `imp_classic.mp4` uses the project offline classic `dsp.impulse_blank` function. This is **not adaptive ringing blanker v3**.
- `media/historic_raw.mp4`, `historic_m05.mp4`: converted from user-supplied original matched `audio.zip` WAVs `narrator_1673_minus5_original.wav` and `narrator_1673_minus5_m09_a90_cap30.wav`, preserving the source pair. The latter is an archive-selected continuity model result, **not** the standard DPDF model in the recent WER charts.
- `media/bandscope-comb.mp4` and `bandscope-dpdf.mp4`: six-second **offline animated FFT spectra reconstructed from those matched audio tracks**, labelled as replays on the video itself. They are **not recordings of the running SSB Speech Lab web app**. The real v4.2.0 application screen is shown in `assets/screenshots/`; its static screenshots originate from local rendering of supplied `interface.html` before audio was loaded. Live native bandscope video capture still needs a functioning browser/receiver runtime.
- The verified trained RNNoise model output is **not shipped** as a listening track because its matching inference binary was unavailable in this build context. The WER data are still displayed with links to original reports. Do not synthesize an RNNoise-labelled waveform from a different model.

All MP4 audio tracks use AAC encoding (mono, 16 kHz); video is H.264 MP4. MP4/AAC is lossy, so comparative listening is illustrative rather than a replacement for original lossless listening or formal paired human testing. Tracks within a matched set use a common gain factor, not individual loudness normalization. Model checkpoints, the original radio recordings, large datasets and transcripts are not bundled with this public-facing exhibit.

## Reproducibility of numerical claims

Primary tables come from these existing private-repository reports:

- [`experiments/dpdf-ceiling-tradeoff-20261106/FINAL_REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/main/experiments/dpdf-ceiling-tradeoff-20261106/FINAL_REPORT.md)
- [`experiments/rnnoise-native-temporal-onset-pitch-20261107/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/main/experiments/rnnoise-native-temporal-onset-pitch-20261107/REPORT.md)
- [`experiments/rnnoise-ssb-trained-20261107/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/main/experiments/rnnoise-ssb-trained-20261107/REPORT.md)
- [`experiments/wdsp-gaussian-20261107/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/main/experiments/wdsp-gaussian-20261107/REPORT.md)
- [`app/SSB_Speech_Lab_v4_2_0/PIPELINE.md`](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/PIPELINE.md)

Comparisons across different experimental noise realizations, ASR settings or cohorts **must not** be treated as paired results. The charts intentionally use separate tabs and disclose sample sizes and limitations.

## GitHub Pages deployment

The site source is intended for `site/` at the root of `mbiehl66/SSB-Lab`. The repository also contains a Pages workflow at `.github/workflows/publish-ssb-site.yml`, triggered by changes to this folder. GitHub **must have Pages enabled**, with `Settings → Pages → Build and deployment → Source: GitHub Actions`. A private source repository requires a GitHub plan that supports private-repository Pages. Unless restricted by an enterprise feature, **published Pages are public even if the source repository is private**. The expected project URL is `https://mbiehl66.github.io/SSB-Lab/` *only after Pages reports a successful deployment*. Do not distribute that address as live before confirmation.

For other static hosting, publish the contents of this folder with `index.html` at the web root. The site does not require a backend.
