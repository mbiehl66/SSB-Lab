# SSB evaluation library v1 (frozen four-speaker pilot)

Run all training/inference/ASR locally. Git is for versioned protocol, source, per-case results, and cached baseline scores, not CI compute. This pilot is a development screen, not a final holdout.

- eval_lib.py: deterministic case selection, 8-kHz 300–3100-Hz Gaussian mixtures, word counts, content-addressed ASR cache, pooled WRR/WER.
- protocol.json: frozen case IDs, source FLAC SHA256, transcripts, ASR model/tokenizer hashes and decoder settings, SNRs and seed. Each case has 10 s of preceding context for enhancement and one scored 5–12-s utterance; ASR sees only scored interval.
- baseline_cache.jsonl: 24 previously evaluated NR-off audio/ASR keys and counts; reuse via Cache.score. A different waveform, reference or decoder configuration misses the cache. Exact floating-point reproducibility is required; differences in scipy/numpy/resampling can cause a legitimate cache miss.
- Baseline counts are pooled by reference words, WRR=100*(N-S-D)/N; WER=100*(S+D+I)/N. Insertions do not enter WRR.
- To add a filter, supply a local processing adapter and call build_cases, mixture, Cache.score, pooled. Use independent output directories keyed by model/checkpoint/protocol/settings, append per-case results as each completes, then commit logs, manifest, hashes, configuration and summaries. Preserve failed experiments. Avoid rerunning existing raw audio ASR if cache hits.
- A larger development set, multiple noise seeds, real HF noise, clean control and separate final holdout must follow. Do not repeatedly tune on this test split and call it a final holdout. Do not mix scores with older experiments using different protocol.
- Baseline cache transcriptions were transcribed from the execution log; S/D/I and keys are retained. Processed transcripts and per-case counts are archived in the experiment's observations.jsonl and asr_cache.jsonl.
- Current library is a first reusable implementation; no CI or automated GitHub training is configured.
