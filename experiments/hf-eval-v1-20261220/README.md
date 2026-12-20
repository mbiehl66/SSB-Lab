# HF-EVAL v1 — 2026-12-20

A frozen component-based HF/SSB audio benchmark for noise reduction and speech intelligibility. 16 kHz mono, nominal 250–2950 Hz passband (sixth-order Butterworth, zero-phase offline filtering). Designed for SSB Speech Lab and offline testing, not a calibrated RF simulator. No recognition or denoiser comparison has been executed as part of this dataset construction.

## Split design

| Split | Speakers | Clean utterances | Matched pairs | Five-anchor mixtures | Purpose |
|---|---:|---:|---:|---:|---|
| dev | 16 | 32 | 320 | 1600 | tuning |
| heldout_dev | 8 | 16 | 160 | 800 | supplementary validation, original LibriSpeech dev-clean |
| validation | 8 | 16 | 160 | 800 | primary holdout, original LibriSpeech test-clean |
| Total | 32 | 64 | 640 | 3200 | |

Equal female/male counts in each split, two complete 6–11 s utterances per speaker, different chapters where available. 41 known previously used speakers excluded (see protocol.json for exact set; this does not establish exclusion from every historical experiment or model training). The remaining eight test-clean speakers in the supplied archive form the primary holdout. The supplemental dev-clean holdout is labeled separately and should not be called untouched official test data. Never select parameters on either holdout; for repeated tuning allocate a new holdout. All ten conditions crossed with all utterances and all five SNRs. Conditions have equal sample counts but equal weighting is a stress-test convention, not real-world prevalence. The two validation cohorts share the same pool of interference recordings, while source files assigned to dev are disjoint from validation sources. Related TV, French SSB, N9MN power-line, solar and furnace recordings are grouped as far as names allow; site/device independence and signal purity are not certified. Only two QRM source files in validation, and several recorded sources reused across utterances. Treat speakers and source recordings as clusters, not every mixture as independent.

## Ten impairment classes

* diffuse_white: filtered independent Gaussian samples.
* colored_background: smoothed median STFT spectrum from lowest-energy 15% windows in selected SSB/radio recordings (up to first 180 s); no claim these are verified pure noise. Add illustrative tilts drawn near -3, -1.5, +1.5 or -4.5 dB/octave. Spectrum-shaped Gaussian noise, not recorded waveform.
* impulsive_qrn: synthetic Poisson-distributed broadband decaying impulses (nominal 2.4/s, 1–35 ms), mixed with diffuse noise. Stress model, not calibrated lightning statistics.
* recorded_pulsed: labeled electrical fence, power-line, snow-static or electric-blanket noise, plus diffuse noise. File labels not independently confirmed by listening.
* recorded_electronics: labeled electronics, switching/power-line broadband, solar/furnace interference plus diffuse noise. Solar/furnace families held out from dev.
* tonal_digital_qrm: drifting carrier plus keyed tones, not protocol-accurate digital modulation.
* cochannel_ssb_qrm: recorded radio reception (SSB conversation and dual-receiver traffic) as interference, plus diffuse noise. Contains potentially intelligible competing speech, not a clean noise recording; target transcript only is scored. The dual-receiver file uses first channel, not an average. QRM station identity, receiver settings and radio content not independently verified.
* flat_qsb: 12–25 dB cyclic attenuation, 2–7 s periods, matched diffuse background.
* selective_qsb: simplified analytic-signal two-path Gaussian complex fading, delayed path 0.5–2.5 ms, smoothing parameter 0.15–0.8 Hz. Inspired by Watterson/ITU-R F.1487; not a standards-conformant simulator. Both QSB classes share the original white-noise realization with unfaded diffuse control for paired comparisons.
* compound: flat fade, diffuse background, recorded electronics and radio QRM, plus synthetic impulses.

Short source recordings occur as finite events in the target interval, rather than being looped. Source offsets, duration, event position, exact generator seeds, mixing ratios and fading parameters are stored in pairs.csv. Source recordings are user supplied; only processed mixtures/components are provided to user in private artifact, not uploaded as public Git assets. Actual ambient-noise-only recordings from varied bands/sites would be a valuable next addition. All source labels are as supplied; unknown hardware, AGC, NR, prior filtering and codecs limit physical interpretation. This corpus uses linear post-demodulation addition, not RF front-end overload, receiver AGC interaction, exact SSB adjacent-channel leakage, IQ or real on-air target speech. Recorded QRM also has its own noise floor.

## SNR and scoring

SNR is target-to-total-interference power across the complete utterance interval (including its internal pauses), after fading and passband filtering; not active-speech-only SNR, instantaneous SNR, or pre-fade SNR. SNRs: -10, -5, 0, +5, +10 dB. Use established weights 0.10, 0.325, 0.325, 0.20, 0.05 respectively. Six seconds of lead-in, three seconds tail. Use score_start_sample and score_end_sample for ASR after filter latency alignment. Keep lead/tail through DSP processing. Compute WRR=(N-S-D)/N, pool word counts within each noise type and anchor, weight SNRs, then report each impairment separately and equal-condition mean as a benchmark index, not a field-estimated mixture. QRM target insertions excluded from WRR but report insertion rate separately to expose recognition of competing speech. Bootstrap by speaker (and account for repeated noise sources in sensitivity checks); report results for primary and supplementary holdout separately. No production changes or ASR results in this version.

## Files and operation

- speech.csv: target utterance metadata, corpus, sex, transcript, sample boundaries and original FLAC hash.
- pairs.csv: component paths, SHA-256 hashes, deterministic seeds and source/impairment parameters. `noise_path` is interference-only. `target_path` is clean or channel-impaired speech-only. Both component files are independently peak-normalized to 0.8 for storage; **use the manifest gains**, not raw file amplitudes, to reproduce mixtures.
- manifest.csv: all 3200 cases with gain coefficients, measured SNR, target transcript, score boundaries and peak. Mixture = target_gain*target + noise_gain*noise. Same components and target gain across SNRs for each pair; gain chosen conservatively for -15 dB peak headroom.
- recording_inventory.csv: 38 original audio sources, original file hash, duration, assignment, robust PSD slope across 400–2600 Hz, flatness, excess kurtosis, crest factor and 100 ms RMS level spread; metrics after 250–2950 Hz filtering, first audio channel.
- noise_metrics.csv: corresponding measurements for 640 generated interference realizations.
- protocol.json: split assignment, exclusions, class definitions, random seed, SNR weights.
- audit.json: full numerical and integrity verification of stored components and all mixtures.
- build_dataset.py / render.py / verify_dataset.py: executable generator, renderer, and audit. Runtime: Python 3.13.5, NumPy 2.3.5, SciPy 1.17.0, SoundFile 0.13.1, ffmpeg. For full rebuild, extract dev-clean.tar.gz and test-clean.tar.gz into a working directory containing LibriSpeech; extract RFI Samples.zip and SSB Recordings.zip audio members into that same work directory (exclude __MACOSX and images). Keep supplied four MP4 files in base directory. `python build_dataset.py --base /path/to/uploads --work /path/to/work --out /path/to/dataset`.

Render all 800 primary test mixtures as 48 kHz float WAV:

```
python render.py --out /path/to/mixtures --split validation --rate 48000 --format wav --verify
```

Or use the provided ready-to-run 16 kHz PCM16 FLAC primary test set. The renderer writes render_manifest.csv (includes sample rate and scaled boundaries, measured pre-quantization SNR, common peak guard, audio file hashes). 48 kHz or 8 kHz are resampled versions of the 16 kHz canonical components, not independently synthesized signals; 8 kHz is only for firmware-specific tests, not default app evaluation. Do not compare resampled SNR metrics as if exactly identical; renderer reports actual prequantization SNR. For development use `--split dev`, for supplementary holdout `--split heldout_dev`; optional `--modes` and `--snrs` subsets. `python verify_dataset.py .` validates the whole bank. FLAC components stored PCM24 to avoid clipping and retain low-level signals; rendered FLAC PCM16 or float WAV. `requirements.txt` specifies tested Python packages.

## References

LibriSpeech ASR corpus (Vassil Panayotov, 2014), CC BY 4.0; https://www.openslr.org/12/ ; see LIBRISPEECH_LICENSE.txt.
ITU-R P.372 (Radio noise): https://www.itu.int/rec/R-REC-P.372 ; SM.1753 (radio-noise measurement): https://www.itu.int/rec/R-REC-SM.1753 ; F.1487 (HF channel simulation): https://www.itu.int/rec/R-REC-F.1487 .
Witvliet et al. (2023), Separation of Ambient Radio Noise and Radio Signals Received via Ionospheric Propagation, Atmosphere 14(3), 529: https://doi.org/10.3390/atmos14030529 .
