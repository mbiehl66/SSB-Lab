# Receiver-noise excerpt audit — 5 November 2026

**STATUS: SPEECH-FREE AUDIO NOT CERTIFIED; LISTENING APPROVAL REQUIRED.**

This directory records short receiver-noise *candidates* extracted from the user's existing `SSB Recordings.zip`. The five FLAC files, spectrograms, and a self-contained listening-review web page were delivered in the conversation artifact `SSB_Receiver_Noise_Candidate_Audit_20261105.zip`. Binary recordings are not stored in Git because the repository excludes audio assets and their redistribution terms are unverified.

## Source and method

The input is the 24.3-minute stereo file `Dual Receivers - CM87tj-FN21mh websdr_recording_2017-06-25T15_34.mp3` inside `SSB Recordings.zip`. Left and right channels are screened individually; they are **not independent receiver sites**. Source file SHA-256 and exact sample intervals appear in [manifest.json](manifest.json).

Screening used (i) the project's v7 CNN-GRU speech detector, (ii) magnitude spectrogram inspection and (iii) offline Faster-Whisper base.en with and without an ASR VAD gate. Standard WebRTC VAD was unsuitable because it classified almost all steady radio hiss as speech. Five of ten initial short clips returned speechlike ASR transcripts and were rejected. The five retained clips returned no words in either ASR mode, but empty output **does not guarantee** speech absence: a separate 32-second interval showed clear voice-formant harmonics despite empty ASR transcription. That longer interval was rejected.

Priority for listening audit: `L_0665` and `R_1414`. The other three candidates require greater scrutiny; `L_0015` has possible weak harmonic structure and should not be used without approval.

The 8 kHz MP3 stereo file was decoded with ffmpeg, cut on exact whole-second boundaries by channel, then exported to mono FLAC PCM16 **without an added bandpass, suppression, or gain change**. Rebuild the files with `python extract_noise_candidates.py --source-zip "/path/to/SSB Recordings.zip"`. Rebuilt FLAC SHA-256 hashes are checked against the manifest.

## Spectral comparison

Four candidate excerpts have nearly constant within-band power spectral density between 300 and 2700 Hz: zero-mean spectral variation 0.72–1.14 dB, compared with 0.35 dB for a 15-second simulated, bandlimited Gaussian example in the associated audit report. Receiver recordings have a sharper high-frequency rolloff around 2.8 kHz. This is a limited **spectral** comparison, not an equivalence test for nonstationarity, impulsive interference, or intelligibility effects.

## Use in further testing

1. Obtain the listening review; reject any clip containing *any* voice, CW/digital transmission, broadcast, tones, or abrupt changes in receiver configuration.
2. Avoid reusing overlapping clips or opposite channels at the same timestamp as statistically independent receiver noise.
3. Mix separately prepared, once-bandlimited clean speech at exact **scored-region SNR**, preserving 10 seconds of neural warm-up. Do **not** apply an additional receiver bandpass to these already receiver-filtered noise files when assessing broadband suppression.
4. Evaluate unfiltered, conventional-only, direct DPDFNet-2, and conventional→DPDFNet-2 at matched levels; measure pooled/speaker-level WER, quiet-noise attenuation, and speech continuity. Retain 0/0/0, low-mask, and 5/30/65 distortion controls.
5. Reserve a separate receiver/location or non-overlapping recordings for final confirmation; the current source provides **one** actual receiver session only, not multiple independent noise conditions.

A fresh 2–3 minute WebSDR recording without speech would be preferable for a confirmatory dataset because the strongest approved-candidate intervals are short and originate from one recording. Suitable verified starting pages include [KFS WebSDR](https://www.kfsdr.com/) and [University of Twente WebSDR](http://websdr.ewi.utwente.nl:8901/).

This audit does not change live SSB Lab presets or revise the prior synthetic-noise WER conclusions.
