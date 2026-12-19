# Fixed-configuration MVDR optimization — 2026-12-18/19

Completed locally: 345 unique acoustic evaluations (22 MVDR configurations plus spectral reference, 3 speakers x 5 SNRs), 75 development recognition rows (45 new + 30 reference/original exact waveform-hash, source-hash and reference-text matched cache hits), 45 fresh validation recognition rows. Development 5105/7021/3729 (68 words per anchor); validation 7127/4992/8463 (45 words per anchor), disjoint within this study but previously used in project, new noise seed 20261228+speaker. Stationary bandlimited Gaussian noise, reconstructed 8 kHz FFT256/hop64 spectral baseline, not exact production candidate or stock NR. Fixed weights .10/.325/.325/.20/.05 at -10/-5/0/+5/+10; pool counts before weighting. Same parameter configuration at every SNR, except existing scalar NR dial exponents. Original ASR model/tokenizer hashes verified; CPU int8 beam2 temp0, no VAD/previous text; unsupported Python3.13/CT2 4.8.5 shim remains. No external inference. 99 incomplete initial acoustic rows discarded from analysis after changing non-original matrix solve to precomputed normalized inverse, then all 345 regenerated. Resumed on timeouts. No new production changes.

## Parameters
Original: 24 ms covariance EMA, 35% diagonal load, 50% blend, 16 ms frame spacing, base confidence shrinkage. OAT variants: covariance 16/32/48/64 ms; load .2/.5/.75; blend .25/.4/.6/.75; spacing 8/24 ms; additional continuous blend confidence exponents .5/1/2. Five additional joint configurations (tau ms, load, blend, spacing ms, extra exponent): (32,.5,.4,16,1), (16,.5,.6,8,1), (48,.75,.4,16,1), (32,.75,.6,24,.5), (16,.35,.4,16,2). Acoustic shortlist: 75% blend (highest SNR gain), 8ms spacing (highest high-band SNR), exponent2 confidence limiting. 75% selected after development because near-reference WRR, high SNR gain, lower insertions. Not exhaustive ASR optimization.

## Weighted results
CSV columns: cohort,method,WRR,WER,noise_att,speech_att,SNR_gain,high_band_att,high_band_out_SNR. Acoustic metrics dB; ASR metrics percentages. Rounded.
```csv
development,base,61.4338,48.0147,12.8637,2.8312,10.0325,5.1896,5.9919
development,original,63.3088,55.7353,13.4737,2.5780,10.8957,5.0173,6.4717
development,blend75,61.6176,45.1838,13.6585,2.3835,11.2750,4.8828,6.6528
development,lag8,60.4412,65.2574,13.7048,2.7645,10.9403,4.9459,6.7508
development,limit2,59.9632,47.9412,13.5062,2.5774,10.9288,5.0082,6.5230
validation,base,45.1111,80.6667,12.8216,3.0292,9.7924,10.6420,-2.8301
validation,original,48.0000,62.6667,13.4225,2.8106,10.6120,10.7958,-2.7458
validation,blend75,43.1667,75.7222,13.6062,2.6280,10.9782,10.7169,-2.6481
pooled,base,54.9336,61.0177,12.8427,2.9302,9.9124,7.9158,1.5809
pooled,original,57.2124,58.4956,13.4481,2.6943,10.7538,7.9066,1.8630
pooled,blend75,54.2699,57.3451,13.6324,2.5058,11.1266,7.7998,2.0024
```

Recovered words/insertions per anchor, development N=68, validation N=45.
```csv
cohort,snr,base,original,blend75
development,-10,6/7,4/95,3/0
development,-5,29/13,31/6,29/9
development,0,50/4,53/4,53/4
development,5,62/1,61/1,59/2
development,10,62/0,63/0,63/0
validation,-10,2/73,2/5,3/16
validation,-5,9/7,12/8,8/15
validation,0,27/5,28/4,25/5
validation,5,32/2,32/2,32/2
validation,10,40/0,40/0,40/0
```

Original improved WRR in both cohorts, pooled +2.2788 pp, SNR gain +.8414 dB, noise attenuation +.6055 dB. 75% increased SNR but validation WRR declined. Original has -10 pooled insertions 100 vs80 reference; no reliable low-SNR benefit. Retain 50% experimental configuration; no promotion. Six speakers, 113 words per anchor pooled, descriptive not significance/noninferiority. High-band metric acoustic proxy, not direct sibilant recognition. No real HF/QSB, exact production comparator, TI timing or dial monotonicity test. Full local source, raw outputs, logs, reproducibility and all parameter results committed in local Git bundle, commit 3cdb346dc5744cc2d1df504eeba41dc729ac75a8 (archive mvdr_optimization.zip, bundle mvdr_optimization.bundle). GitHub contains this report, not complete local bundle.