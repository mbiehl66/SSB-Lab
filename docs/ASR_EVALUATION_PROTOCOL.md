# SSB Lab — current ASR evaluation and reporting protocol

**Effective:** 2026-11-08. Applies prospectively to SSB Speech Lab evaluation; does not retroactively modify archived scores.

## Primary ASR decoding
- Use Faster-Whisper ASR **beam size = 2**, consistently for all signal-processing candidates, raw reference mixtures, and SNR/noise conditions.
- **Beam 3** may be used only as an explicitly labelled sensitivity analysis; do not select beam per model or sample based on WER.
- Keep the same model, language selection, VAD setting, audio resampling, prompt carry-over, decoding temperature, and scoring normalization across competitors. Record those settings in every experiment's manifest.

## Replication and reporting
- Each evaluation **bucket (cell)** consists of **8 held-out audio clips** at a prespecified SNR and noise/QSB condition, with the identical source clips and noise waveforms used across processing methods.
- For the **requested headline WER**, compute per-clip WER, **exclude the single clip with the highest WER in that processing method's bucket**, and pool word-level substitutions + deletions + insertions over reference words in the **remaining 7 clips**. Retain the full eight scores and identities; document ties and the exclusion rule.
- Always save **untrimmed 8-clip WER** and **7-clip trimmed WER**. To prevent misleading comparisons from different samples being removed for each algorithm, also report a **strictly paired common-exclusion comparison**: choose the excluded clip using the raw/no-processing reference WER and exclude that **same clip** from every processor at that SNR/noise/QSB condition.
- Preserve per-clip hypotheses, S/D/I counts, reference word count, speaker IDs, audio hashes, noise seed, nominal SNR, and measured SNR. Summaries are descriptive, especially where Whisper generates large insertion bursts.
- Prefer speaker-disjoint and noise-realization-disjoint confirmation data. Report uncertainty at the **speaker** level when multiple clips share a speaker. Do not interpret trimmed WER as an unbiased mean or a formal measure of human intelligibility.

## Interpretation
- Beam 2 is the established practical project default; beam 3 is a predeclared optional robustness check. There is **no established general equivalence** between Whisper beam width and human auditory perception. Human listening judgments and consonant continuity remain separate evaluation criteria.
- Do not mix these new results with older beam-1 or beam-5 reports or previously retracted short-state training experiments.
