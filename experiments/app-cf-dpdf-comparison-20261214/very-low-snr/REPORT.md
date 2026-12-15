# Results: very-low-SNR CF study

64 new observations completed in local environment; 28 matched development reference rows reused, 92 total. See PROTOCOL.md and new_observations.csv. Independent confirmation speakers 4992, 5105, 5142, 5639. No production changes.

| Set | Input SNR | Raw WRR | Current CF WRR | Harmonic CF WRR | DD + harmonic WRR |
|---|---:|---:|---:|---:|---:|
| Development | -10 | 4.7619 | 7.6190 | 10.4762 | 11.4286 |
| Development | -15 | 0 | 1.9048 | 1.9048 | 1.9048 |
| Confirmation | -10 | 4.5872 | 1.8349 | 11.0092 | 8.2569 |
| Confirmation | -15 | 1.8349 | 1.8349 | 4.5872 | 2.7523 |
| Pooled | -10 | 4.6729 | 4.6729 | 10.7477 | 9.8131 |
| Pooled | -15 | .9346 | 1.8692 | 3.2710 | 2.3364 |

Development-only DD WRR 8.5714% at -10, 1.9048% at -15. Prior matched warm-only WRR 5.7143% at -10. DPDF-2/8 development references 10.4762/17.1429% at -10, not reevaluated at -15 or on confirmation. All pooled rows have 214 reference words. Harmonic CF improves all four confirmation speakers at -10, and two of four at -15 (others unchanged); pooled -10 correct count 10->23, -15 4->7. Pooled -10 WER 95.3271% (baseline), 92.0561% (harmonic), 104.2056% (DD+harmonic), with respective insertions 0,6,30. At -15 WER 98.1308/96.7290/97.6636. Pooled SI-SDR at -10: raw -9.8939, baseline -4.8405, harmonic -3.0265, DD+harmonic -5.4419 dB; at -15: raw -14.8126, baseline -11.5824, harmonic -9.8974, DD+harmonic -11.6321 dB. Pooled noise-only attenuation 0/.7686/13.5443/7.6454 dB, same at both SNRs because noise waveform scales without gain normalization and initial state is effectively scale invariant. Noise-only attenuation is not speech-interval residual noise.

Decision: harmonic preservation plus warm initialization is the strongest candidate to continue, not combined DD. Its higher WRR than baseline replicates, although confirmation did not separately compare warm-only, so cannot attribute improvement solely to harmonic term. At -15 the absolute number of correct words remains tiny; useful stress test, not evidence of usable speech. Current v2 WRR assigns -10 10% and -15 zero. No independently measured full-grid weighted score; projected original four-speaker weighted WRR with warm at -5 and harmonic at -10, unchanged other SNRs, 62.62% (vs 59.24% original), exploratory only. The -15 level was held at 9 (no calibrated setting). No higher-SNR, real HF noise, speech-at-start, listening, CPU/latency validation or significance testing. One duplicate-worker launch was stopped and contaminated confirmation files discarded before clean rerun. Next tune harmonic confidence and time smoothing on separate development speakers, preserve consonants, and confirm -12.5/-10/-7.5/-5 dB without compromising -5 benefit. Keep software unchanged pending validation.
