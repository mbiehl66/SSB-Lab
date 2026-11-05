# Single-speaker SSB Gaussian-noise benchmark (5 Nov 2026)

**Scope:** precisely one known English narrator plus seeded Gaussian noise band-limited to 250–2950 Hz. No co-channel speech, solar noise, recorded QSO, CW or music.

The *previous* regular-radio pilot was invalid for background-noise benchmarking because the purported radio-noise clip contained speech. See [erratum](../../experiments/regular-radio-20261105/ERRATUM_SPEECH_CONTAMINATION.md).

## Versioned dataset specification

- Source: LibriSpeech **dev-clean** (OpenSLR corpus; exact utterance IDs below). Two speakers with separate 10-second same-speaker warm-up and scored utterance; target transcripts read from LibriSpeech.
- Speaker 174: target `174-84280-0001`, warm-up `174-84280-0002`.
- Speaker 2078: target `2078-142845-0031`, warm-ups `2078-142845-0027` and `2078-142845-0001`.
- SNR: −10, −7.5, −5, −2.5, 0, +2.5, +5, +10 dB, calculated after warm-up from target clean/noise RMS.
- Fixed noise seed per speaker `20261105+97*speaker_ID` (identical noise realization across SNR, scaled in amplitude).
- One 4th-order zero-phase Butterworth bandpass (250–2950 Hz, 16 kHz) on original clean speech and generated noise *before* mixing, **no additional receiver bandpass**.
- Original offline conventional chain: multiframe Wiener → time-frequency mask → spectral (module `app/SSB_Speech_Lab_v4_2_0/broadband_chain.py`). The checked control examples are 2/10/20, 5/15/25, 5/30/65.
- 16 kHz, PCM-16 FLAC; matching gain across *all* methods for each speaker/SNR; avoid independent method loudness normalization.

This Git repository has an established policy excluding large audio assets, via `.gitignore`. **The 38 MB audio tracks are not committed as Git blobs.** The generated archive remains available through the associated IF Audio Processing project conversation; `manifest.json` and `build_clean_noise.py` are a reproducible specification, rather than a claim that the binary audio is hosted here.

## Regenerate from the source corpus

Download/extract LibriSpeech dev-clean, place the files in `_source/LibriSpeech/dev-clean` alongside `build_clean_noise.py` (or change the `SOURCE` variable), and run:

```bash
python -m pip install numpy scipy soundfile
python build_clean_noise.py
python test_clean_noise.py
```

`build_clean_noise.py` loads the conventional-chain implementation from `../../app/SSB_Speech_Lab_v4_2_0/broadband_chain.py` when `_source/broadband_chain.py` is missing; the script is faithful to the archived generator.

## Research validity

The two fixed narrators are **development/listening controls, not a held-out test set**. Treat the -10 to +10 dB grid as SNR-controlled repeat measurements, not 16 independent speakers. For meaningful selection, optimize CF and DPDF jointly over new development speakers and radio noise realizations. Freeze settings before any held-out evaluation. Report raw/no-processing WER, CF alone, DPDF from 0/0/0, and CF→DPDF at each SNR. Above 0 dB, limit WER deterioration while measuring noise reduction separately. Avoid selecting on SI-SDR alone. The signal is *Gaussian receiver-like hiss*, not independently recorded real HF radio noise.

The experiment deliberately omits RNNoise, as the earlier listening and ASR evidence did not support continuing that branch.
