# SSB Lab: causal 60 / 100 / 150 ms look-ahead onset pilot

**Completed 6 November 2026.** This is an executed **experimental** benchmark, not a modification of the live SSB Lab application.

## Listen

Open **`long_listening/index.html`** after extracting this archive. It offers four approximately 66–71 second test conditions (two speakers, −5 and 0 dB SNR), with unfiltered audio, uninterrupted DPDF at an experimental 30 dB post-model suppression ceiling, and 60/100/150 ms look-ahead protection to a 0 dB onset ceiling for exactly 200 ms. Switch processing methods without losing your approximate playback position, and use the onset-jump buttons.

These longer listening clips contain **distinct audiobook passages** with 2-second pauses, not repeated text. They use the exploratory more-permissive re-arm detector and have **not themselves been WER-scored**. The measured WER tables instead come from two repeated presentations of one known reference utterance for each of four speakers at −5/0 dB.

## Result tables

- `REPORT.md`: design, results, timing correction, limitations.
- `observations.csv`: all 160 evaluated ASR observations, original references and recognized hypotheses.
- `summary.csv`: WER, first-five-word errors, clean-correlated gain, pre-onset loudness, noise attenuation.
- `paired_bootstrap.csv`: paired differences with **speaker-cluster** bootstrap; only four independent speakers.
- `long_listening/manifest.json`: audio durations, true onset markers for navigation only, detector trigger timestamps.

## Reproduction

Sources from the user's IF Audio Processing Project are required: `dev-clean.tar.gz`, `wisper.zip` (CTranslate2 base.en), `dpdfnet2_8khz(1).onnx`, and `SSB_DPDF_Ceiling_Tradeoff_20261106.zip` (contains the corpus target manifest). These model/corpus archives are not re-distributed.

The Python scripts used in the test are included, together with the unchanged `old/SSB_Onset_Investigation_20261106/onset_probe.py` helper from the prior experiment. The helper has project-local input paths under `/mnt/data/`, which may need adjustment outside this project. Extract the Whisper model into `model/` next to the scripts. Install `numpy`, `scipy`, `soundfile`, `dpdfnet`, `onnxruntime`, `faster-whisper` in a compatible Python environment. Then run:

```
python test_pilot.py
python run_pilot.py
python check_detectors.py
python run_rearm.py
python summarize.py
python build_listening.py
```

The main experiment scripts write atomic per-utterance JSON records. Their outputs are collected into CSVs by `summarize.py`. **Do not treat the second, adjusted re-arm detector as an independently validated model.**

**No application settings changed.**