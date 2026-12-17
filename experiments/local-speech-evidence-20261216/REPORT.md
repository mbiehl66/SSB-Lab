# Local speech evidence screening — 2026-12-16

Executed locally: 81 fresh ASR observations (45 phase/cepstral/harmonic, 30 band/modulation, 6 additional-speaker 0 dB confirmation). 30 cached reference rows across two primary tests, representing 15 unique observations, all waveform and source SHA256 checked. Primary cohort 5105/7021/3729, 68 reference words per SNR, same seed 20261216+speaker ID, same reconstructed 8 kHz FFT256 hop64 reference as parent oracle pilot, not the exact latest adaptive gate/limited512 implementation. Fresh 0 dB cohort 7127/4992/8463, 45 reference words, seeds 20261217+speaker ID. Historical exposure unknown. Stationary bandlimited Gaussian noise, one realization per speaker. All additional detectors use mixture only; cepstral calculation uses configured manual dial exponent. No global VAD. Centered offline STFT; candidate temporal operations causal. Same unsupported Python3.13/CT2 4.8.5 shim; model/tokenizer hashes verified; no external inference. No real RF/QSB, quiet-tail, target timing or hardware validation. No statistical inference. No production changes.

## Weighted results
SNR anchors -10/-5/0/+5/+10 weighted .10/.325/.325/.20/.05. WRR excludes insertions, WER includes them. Noise and speech attenuation measured on separate components under same mixture mask.

| method | WRR % | WER % | noise att dB | speech att dB | SNR gain dB |
|---|---:|---:|---:|---:|---:|
| base |61.433824|48.014706|12.863747|2.831215|10.032531|
| phase |59.227941|49.264706|12.745193|2.722740|10.022453|
| cepstral |59.485294|90.772059|13.069101|3.360926|9.708175|
| harmonic |59.522059|46.433824|12.769943|2.724987|10.044955|
| band |57.389706|80.367647|12.249668|2.899312|9.350356|
| modulation |60.588235|64.558824|12.854039|2.699720|10.154319|

Per-SNR recovered words / insertions, N=68 per cell. Order base, phase, cepstral, harmonic, band, modulation.
```csv
snr,base,phase,cepstral,harmonic,band,modulation
-10,6/7,4/7,6/293,6/6,2/219,7/100
-5,29/13,25/11,22/12,26/9,23/8,28/16
0,50/4,50/4,54/3,49/1,50/3,50/4
5,62/1,62/1,60/0,62/1,60/1,60/3
10,62/0,62/0,63/0,62/0,62/0,63/0
```
Independent follow-up at 0 dB base29/45 (7 insertions), cepstral26/45 (6 insertions); pooled 79/113 vs 80/113. No replication of original benefit.

## Method details
Phase: magnitude of complex EMA (.72 previous) of normalized adjacent-frame phase increments, confidence clip((coh-.72)/.23) times local gain evidence clip((3-bin mean gain-.16)/.40); boost .25*confidence*(1-gain). Overlap can create noise coherence and narrow persistent interference can be protected.
Cepstral: invert clipped baseline gain via configured exponent, logit, irfft, lifter taper from 12 to24 quefrency samples, EMA .65, transform back, blend logit .65/.35, reapply exponent/floor, bound difference ±.12. Not a complete temporal cepstral smoothing algorithm for a priori SNR.
Harmonic: log power minus Gaussian frequency smoothing sigma4 bins, restrict 300–3100Hz, EMA .6, inverse real FFT, abs peak across lags25–100, peak/median confidence clip((ratio-3)/4), Gaussian harmonic distance sigma22Hz, local gain confidence clip((gain-.15)/.45), protect 300–2500Hz by .30*confidence*(1-gain).
Band: gain raised to 1+.12*clip((900-f)/400)-.16*clip((f-1400)/600), floor .1.
Modulation: five bands with edges 0/500/1000/1600/2300/4001 Hz, 24ms/240ms causal envelope EMAs, rise dB=10log10(fast/slow), transient clip((rise-1)/5), stable 1-clip(abs(rise)/3), local clip((gain-.12)/.35); mask=gain+.18*transient*local*(1-gain)-.10*stable*(1-local)*gain, clipped .1–1. All thresholds single engineering choices, not optimized.

Reject all five tested configurations. Next restore exact reference and test compact discriminative time-frequency mask estimation (not binary VAD); derive labels from oracle and validate on independent speakers/noise. A low-dimensional calibrated estimator can be implemented without neural inference. Full source, raw JSONL, summaries, prior reference, logs and local Git bundle in conversation archive nr_local_evidence.zip; local git commit 267aa1af50ff6ea5050122e4941f2a44bb589258.
