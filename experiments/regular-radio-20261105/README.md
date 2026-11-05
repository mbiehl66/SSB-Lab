# Reproducible regular-radio WER pilot

This directory contains a *small, synthetic radio-noise mixture* pilot and detailed word-level results. Its findings are reported in [REPORT.md](REPORT.md). It is not a tested live-radio configuration and must not be used to replace v4.2.0 presets without broader validation.

## Offline requirements

Python >=3.12 with `numpy`, `scipy`, `soundfile`, `faster-whisper`, `dpdfnet==0.6.0`, `onnxruntime` and `ffmpeg`. Use the supplied wheel bundles rather than an automatic model download; the test uses the supplied offline Whisper directory and the 8-kHz ONNX model.

The source script defaults to assets in `/mnt/data/ssb_regular_noise` and the DPDF ONNX in `/mnt/data`. You can override these locations by setting `SSB_BENCHMARK_ASSETS` to a directory containing:

```
app/SSB_Speech_Lab_v4_2_0/broadband_chain.py
app/SSB_Speech_Lab_v4_2_0/dsp.py
data/LibriSpeech/dev-clean/...
radio/HAM 40m French radio 2021-11-28 7105.0kHz.wav by klankbeeld.mp3
whisper/model.bin
whisper/config.json
...
```

Set `SSB_DPDF_MODEL` to the location of `dpdfnet2_8khz(1).onnx`. All bundled audio and transcript data remain outside the GitHub repository.

## Reproduce the settings

Example **development conventional-alone** sweep:

```sh
python run_regular_radio.py --phase conventional --speakers 422,2902,3576 --snrs=-10,-5,0,5,10 --profiles=000,W02T10S20,W05T15S25,W05T30S65,W10T25S50 --output results.csv
```

Example **joint** sweep with direct DPDF and two experimental suppression floors:

```sh
python run_regular_radio.py --phase hybrid --speakers 422,2902,3576 --snrs=-10,-5,0,5,10 --profiles=000,W02T10S20,W05T15S25,W05T30S65,W10T25S50 --caps=20,25 --output results.csv
```

Direct DPDF on the original unfiltered mixture:

```sh
python run_regular_radio.py --phase rawneural --speakers 422,2902,3576 --snrs=-10,-5,0,5,10 --caps=20 --output results.csv
```

The script is **resumable**: completed rows are keyed by utterance, SNR, conventional strengths, neural variant, ceiling, and noise-file location. To protect hold-out integrity, run the same commands on different speaker IDs with `--output validation.csv` only **after** freezing candidate profiles. Results in the supplied CSVs were obtained by an incremental subset of these calls; the full factorial command above was **not** completed.

Summarize matched rows and run unit checks:

```sh
python make_summary.py
python -m unittest -v test_regular_radio.py
```

For the listening comparison, execute `python create_listening.py` after configuring the assets. All WAVs within each SNR comparison use the same gain; audio is not individually normalized.

**Interpretation:** `raw` = no additional filtering of the synthesized received signal. `front` = blanker plus receiver bandpass. `conv:000` = front with Wiener/mask/spectral all zero. `dpdfraw` = raw→DPDF. `dpdf` = front→conventional→DPDF. The experimental `dpdf_cap` / `dpdfraw_cap` use a magnitude-only spectral attenuation floor; they are not proven bit-equivalent to a production DPDF suppression setting.