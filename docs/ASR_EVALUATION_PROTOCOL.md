# SSB Lab — current ASR evaluation and reporting protocol

**Effective:** 2026-11-08. Applies prospectively to SSB Speech Lab evaluation; does not retroactively modify archived scores.

## Primary four-SNR, no-QSB protocol (prospective update, 2026-11-08)

- **Primary outcome: word recognition rate**, `WRR = 100 × (N − substitutions − deletions) / N`, pooled over reference words. Higher is better. This is the fraction of reference words correctly recovered and **does not penalize inserted/hallucinated words**.
- **Mandatory secondary outcome: WER**, `WER = 100 × (substitutions + deletions + insertions) / N`, together with S/D/I counts. Lower is better; investigate extreme insertions even when WRR improves.
- **Primary test grid:** nominal **−10, −5, 0 and +5 dB SNR**, **no simulated QSB**; eight independent speaker passages per bucket. Prior fading studies remain archived and can inform secondary robustness tests, but QSB is **not part of primary training, selection or scoring** in this phase.
- As before, retain **all-eight**, the **per-processor worst-WER-clip-excluded seven** (calculate both WRR and WER on the retained reference words), and **strictly paired seven** after excluding the same raw-worst-WER clip across all processors. Make the all-eight/paired comparisons central to claims of improvement.
- Changing from three SNRs × QSB on/off (48 clips per model) to four SNRs × no QSB (32 clips) reduces primary **ASR evaluation workload by one-third**, not one-half. Omitting QSB training data alone does not halve the compute of a 20-second training update.
- Preserve archived scores and never mix different test corpora, ASR beams or speakers as though matched. Our experimental `full384` RNNoise has **custom 8 kHz features**, and is **not stock pretrained native RNNoise**.

## Primary ASR decoding
- Use Faster-Whisper ASR **beam size = 2**, consistently for all signal-processing candidates, raw reference mixtures, and SNR/noise conditions.
- **Beam 3** may be used only as an explicitly labelled sensitivity analysis; do not select beam per model or sample based on WER.
- Keep the same model, language selection, VAD setting, audio resampling, prompt carry-over, decoding temperature, and scoring normalization across competitors. Record those settings in every experiment's manifest.

## Replication and reporting
- Each evaluation **bucket (cell)** consists of **8 held-out audio clips** at a prespecified SNR and noise/QSB condition, with the identical source clips and noise waveforms used across processing methods.
- For the **headline WRR**, compute per-clip WER to determine the prespecified exclusion, **exclude the single clip with the highest WER in that processing method's bucket**, and pool correctly recognized reference words over all reference words in the **remaining 7 clips**; also pool WER from S/D/I over those same words. Retain the full eight scores and identities; document ties and the exclusion rule.
- Always save **untrimmed 8-clip WRR and WER** and **7-clip trimmed WRR and WER**. To prevent misleading comparisons from different samples being removed for each algorithm, also report a **strictly paired common-exclusion comparison**: choose the excluded clip using the raw/no-processing reference WER and exclude that **same clip** from every processor at that SNR/noise/QSB condition.
- Preserve per-clip hypotheses, S/D/I counts, reference word count, speaker IDs, audio hashes, noise seed, nominal SNR, and measured SNR. Summaries are descriptive, especially where Whisper generates large insertion bursts.
- Prefer speaker-disjoint and noise-realization-disjoint confirmation data. Report uncertainty at the **speaker** level when multiple clips share a speaker. Do not interpret trimmed WER as an unbiased mean or a formal measure of human intelligibility.

## Interpretation
- Beam 2 is the established practical project default; beam 3 is a predeclared optional robustness check. There is **no established general equivalence** between Whisper beam width and human auditory perception. Human listening judgments and consonant continuity remain separate evaluation criteria.
- Do not mix these new results with older beam-1 or beam-5 reports or previously retracted short-state training experiments.
