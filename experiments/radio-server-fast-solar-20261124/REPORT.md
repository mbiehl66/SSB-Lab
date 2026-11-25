# Phase 25 — selective solar-only acquisition

Base 2b301fd; implementation 12cf1e940ac4f4b3e84c4b0ac0874855174dfe54. User clarified that protection against non-solar suppression is more important than broad detection; blanker, furnace tracker and other filters have separate responsibilities. Preferred new receive-chain solar setting is explicitly solar_profile: fast60. Do not automatically fall back to the broader baseline. Existing baseline retained for backwards compatibility and comparison, existing default unchanged pending integrated release validation.

## Detector
Opt-in fast60 profile: FFT 16384, 50 ms scan cadence, 10 required observations, two confirmations, near-60 Hz lattice (±2 Hz), at least three strong lines on each parity, minimum .35 measured line-energy fraction, at least .05 of line energy in each of three frequency sectors and effective line count >=8. No individual persistent-tone fallback. Some smoothing and persistence intervals adjusted for faster cadence. Rejects 120 Hz-only combs intentionally. No hard VAD acquisition gate: exploratory actual CNN-GRU probe misclassified portions of solar captures as speech and assigned low probabilities to some stationary harmonics. No changes to blanker, furnace algorithm, DPDF weights or suppression coefficients.

## Matched offline screen
50 signals, three profiles, 150 runs, actual front worklet and baseline tracker, prototype profile modifications. 2 actual solar captures; 20 speech-only cases (8 distinct initial speakers plus 4 distinct additional speakers at three tuning offsets each, 12 speakers total); 3 Gaussian cases; one single tone; 8 vowel proxies; 8 stationary broad harmonic controls; 4 synthetic comb positives and 4 comb+speech mixtures. Speech controls not independent at each offset. Prototype and implemented baseline/fast60 exact notch lists and waveform parity on both real solar captures. No actual speech intelligibility evaluation in this phase.

| Outcome | Baseline | General fast | Selective fast60 |
|---|---:|---:|---:|
| Speech cases with unwanted notches | 16/20 | 0/20 | 0/20 |
| Vowel proxy locks | 5/8 | 0/8 | 0/8 |
| Stationary broad harmonic locks | 8/8 | 8/8 | 2/8 |
| Synthetic comb locks | 4/4 | 4/4 | 1/4 |
| Synthetic comb+speech locks | 4/4 | 4/4 | 1/4 |
| Gaussian/single tone with unwanted notches | 1/4 | 0/4 | 0/4 |

Fast60 remaining two harmonic locks are stationary 60 Hz controls. Spectral discrimination of physical source is impossible when signatures coincide. This is a source-specific selectable profile, not a universal comb detector.

Real solar1: no lock under any profile; baseline tiny attenuation .000045 dB, both fast profiles exact bypass. Real solar2: first lock 3.1 vs .7 s; sustained .3 s lock confirmation followed by .5 s cutoff gives 4.2 vs 1.5 s; whole attenuation .736867 vs 2.880276 dB; second-half attenuation 1.633357 vs 3.792473 dB. Same results for both fast profiles on this recording.

## Additional cross-source negative controls
Decoded original two furnace recordings using ffmpeg mono 48k f32le, no gain change, no prefilter; actual baseline and fast60 implemented tracker, original front worklet, same 250–2950 detection range, same prototype spectral analysis. Furnace1 duration 18.155 s: baseline first notch 5 s, max 2, no lock, .009487 dB attenuation; fast60 no notch, no lock, exact PCM bypass. Furnace2 duration 14.805667 s: baseline first notch 12.5 s, max 1, no lock, .000003624 dB attenuation; fast60 no notch, no lock, exact PCM bypass. These are two recordings, not a population-level false-positive estimate.

## Full-chain serial replay
Actual trained 16k DPDFNet + CNN-GRU + IF demodulation + front end + RMS, same synthetic LSB IF from recorded solar2 (4.2667 s), matched inputs, phase24 benchmark. Concurrent first run confounded by other workload; retained separately in raw archive. Serial single trials: baseline contest first lock 3.12 s, DSP p99 6.869 ms, 9 tracker drops/1 analysis reset, 18560 missing neural samples, 3 VAD misses. Fast60 contest lock .72 s, p99 5.203 ms, no drops, no missing neural samples, no VAD misses. Normal fast60 lock .714667 s, p99 7.163 ms, no drops, no missing neural samples, no VAD misses. Both furnace and fast60 contest lock .72 s, p99 6.474 ms, zero tracker drops, 64 missing neural samples, no VAD misses. Single short trials not evidence of statistically attributable timing improvements. No actual hardware or LAN.

20 targeted regression tests passed. Actual implemented baseline/fast60 outputs bit-exact versus respective offline prototype on both solar recordings. No full suite or representative weighted WRR or listening validation; insufficient long real solar2 capture for full speech screen after cutoff. Need representative longer solar recordings, ideally with solar on/off and speech, for validation. Prefer no false acquisition to suppressing every form of solar noise. Do not widen the detector to cover furnace or impulse noise.

## Reproduction
screen.py/replay.js require phase15 layout with decoded noise, exact original baseline solar tracker, worklet host and worklets, LibriSpeech test-clean; use --kind recorded negative heldout challenge stress positive mixed --profile baseline fast50spread fast60. run_fast_serial.py imports phase24 bench_receive_tracking.py; run serially with actual weights. Raw results, original source-hash-verified scripts and logs in phase25_fast_solar_validation.zip. Furnace cross-source script furnace_negative.py and replay_current.js use actual implemented tracker. Summaries in this directory. Keep feature branch, no production-default promotion. Next short combined Mac validation and full-chain quality screen; proceed with radio control and interface rather than repeated broad solar sweeps.
