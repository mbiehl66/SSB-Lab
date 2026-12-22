# Solar comb development and evaluation dataset

Exact source-component distribution of the 40 hash-verified historical mixtures used in the December 2026 solar-comb experiments. Six LibriSpeech test-clean utterances, two development speakers (61,1284) and four evaluation speakers (121,5639,8230,237), 10 development mixtures (Solar 2) and 30 evaluation mixtures (20 Solar 2 and 10 Solar 1 negative controls). Development means filter calibration, not neural-network training. Both splits reuse the same interference recordings; not independent interference sessions. The ten earlier Solar 1 development-plan entries had no archived evaluation hashes and are excluded.

Source files are unmodified FLAC utterances from LibriSpeech test-clean (CC BY 4.0; https://www.openslr.org/12; original LibriVox audiobook narrators and source IDs are identified by LibriSpeech utterance IDs), plus the two project-provided receiver recordings. See metadata/manifest.json for exact transcripts, sample bounds, split labels, SNRs and historical input SHA-256.

## Reproduce

Install FFmpeg and Python dependencies in requirements.txt. Run `python build_dataset.py --out rendered`. The generator writes little-endian mono float32 at 48 kHz, including ten seconds of interference before speech, three seconds after, 250–2950 Hz zero-phase Butterworth preprocessing, speaker-specific noise rotation, 100 ms crossfade repetition, RMS 0.05 and shared peak guard. It asserts every input and target SHA-256 before writing. A mismatch indicates decoder/library/environment differences; do not silently substitute a different mixture. The exact tested runtime versions are recorded in metadata/runtime.txt. WRR anchors -10,-5,0,+5,+10 dB with weights .10,.325,.325,.20,.05. Output files are not stored redundantly in this source-component distribution.

No models or software modified.

Archive SHA-256: `c1b8f4d2ff804d63f95747e200a7d1b668d0052033050620919abc189c025593`. Download and extract `Solar_samples_sources.zip` before running the generator. The rendered mixture hashes are also available in `verified.csv`.
