# Speaker-disjoint replication inputs

Separate from development speakers 174 and 2078. Source: LibriSpeech **dev-clean**. Single speech source only. Four new voices / target utterances:

| Speaker | Scored target utterance |
|---|---|
| 84 | `84-121123-0005` |
| 251 | `251-136532-0003` |
| 1462 | `1462-170138-0024` |
| 6319 | `6319-275224-0011` |

For each speaker, take a same-speaker clean warm-up utterance of at least 10 s, band-limit source speech once at 250–2950 Hz using a 4th-order zero-phase Butterworth filter (16 kHz sample rate), and add seeded Gaussian noise band-limited in the same way. Independent seed rule: `20261105+97*speaker_ID`. For each scored clean passage, rescale the SAME noise realization across requested SNRs −10, −7.5, −5, −2.5, 0, +2.5, +5 and +10 dB; SNR uses scored-part RMS after 10 s warm-up. Preserve word reference from the corresponding `*.trans.txt`.

This is a *development-speaker-disjoint replication set*, not the final test-clean holdout. Compare the pre-frozen selected SNR-specific hybrid against unfiltered and 0/0/0→DPDF on exactly these mixtures. Evaluate WER and SI-SDR separately; be cautious about model selection and tiny sample sizes. Do not relabel this synthetic Gaussian hiss as representative recorded HF receiver noise.

Binary FLAC sample assets live in the project conversation's `SSB_WhiteNoise_Optimization_20261105.zip` bundle, not Git (repository .gitignore intentionally excludes raw/flac audio).
