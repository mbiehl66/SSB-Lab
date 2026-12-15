# Smooth manual NR dial experiment — 2026-12-14

## Objective
Eliminate attenuation reversals, particularly settings 5–9, without sacrificing weighted WRR. This is an experimental candidate, not a production change.

## Method
Reused the 8 kHz hybrid spectral mask, 256-point Hann FFT, 64-sample hop, three-bin smoothing, PSD scale 2.5, 0.1 floor and the calibrated spectral exponent curve from the previous gate experiment. Kept PSD scale 2.5 at every position, including 15; the separately proposed 1.5 scale at −10 dB was NOT combined with this profile. Compare gate depths by levels 1–15:
- spectral only: all zero
- irregular: 0,4,8,12,12,3,12,0,0,0,0,0,0,0,0 dB; 8 ms open/240 ms close except level 6 uses 4/480 ms
- smooth2: 0,1,2,2,2,2,2,1,0,0,0,0,0,0,0 dB
- smooth3: 0,1,2,3,3,3,3,2,1,0.75,0.5,0.25,0,0,0 dB
Both smooth profiles use 4 ms opening, 480 ms closing and the original 0.5/4.5 dB soft knee, mixture-derived evidence. These depths are engineering candidates, not an independently optimized global solution. The 4 ms time constant operates on an 8 ms frame hop.

Fixed-input acoustic comparison: four previously used test speakers (260,2830,2961,3570), seed 25, identical Gaussian mixtures at −10,−5,0,+5,+10,+15 dB across all 15 levels and 4 profiles, 1,440 rows. No −15 dB measurements in this experiment. Noise-only attenuation measured over last second of appended two-second noise tail. One initial process timed out; completed rows preserved, resumed in batches, verified 1,440 unique condition rows. For each speaker/SNR/profile, compute successive differences over 15 levels; count negative changes below −0.0001 dB in full-interval noise attenuation and quiet attenuation. Spectral estimator identical across profiles, gain applied to isolated mixture components for scoring only. Offline, not physical hardware.

Smooth3 selected acoustically for additional attenuation relative to smooth2 with no reversals; 24 new ASR observations at 0,+5,+10 dB, eight reused frozen/test speakers (184 reference words/SNR), same corpus clips and seeds 0/25, exact baseline audio SHA256 matched for all 24 cases. Gate bypass and unchanged spectrum at −10/−5; their earlier off-gate observations are reused. No new −10/−5 recognition runs. Weighted WRR uses 10/32.5/32.5/20/5 percent at −10/−5/0/+5/+10. Same Whisper base.en model, CPU int8 beam 2 and unsupported Python 3.13/CTranslate2 4.8.5 compatibility shim as prior tests. At +15 gate bypass; not weighted. Old irregular gate's weighted reference is the previously validated anchor configuration (later changes at levels 3/6 do not affect anchor values). No WRR tests of the smooth2 profile or intermediate dial positions yet.

## Results
Irregular: 48 quiet-attenuation reversals and 44 full-interval noise reversals in 336 adjacent comparisons each. Smooth2 and smooth3: zero of either. Smooth3 smallest/largest observed quiet step +0.165/+3.517 dB; smallest/largest full-interval noise step +0.091/+3.176 dB. Mean quiet attenuation at levels 5–9: irregular 18.90,12.21,20.00,11.89,12.98; smooth3 11.63,12.21,12.74,13.32,13.70 dB. Thus smoother, not equal increments everywhere; settings 1–4 remain relatively steep. Monotonicity only established on tested conditions and fixed PSD parameters.

Weighted WRR spectral only 46.5761%, irregular 46.9565%, smooth3 47.1060% (approx). Weighted component SNR gains 9.638,9.861,9.737 dB, quiet attenuation 12.860,15.128,13.607 dB. Weighted WER 69.171,68.465,68.139%. Smooth3 WRR at 0/+5/+10 dB 55.978/71.739/83.696% versus spectral-only 53.261/73.370/84.239 and irregular 53.261/75.000/85.326. Small sample, reused speakers, selection is provisional, no evidence of statistical equivalence or superiority. Stronger gate still gives more pause suppression at +5/+10. Do not combine PSD scale 1.5 at level 15 without separate fixed-input monotonicity and WRR checks. No hardware or embedded timing tests and no production changes.

## Reproduction
Use `screen_dial.py` and `wrr_check.py` with the predecessor experiment directory `low_snr_continue/` (reproduce.py, run_gate.py, experiment.py, screen.py, pause.py), previous `softgate/all_observations.csv`, project LibriSpeech ZIP and /tmp/nr_asr. Set OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1, PYTHONPATH=/tmp/nr_compat, LD_PRELOAD=/tmp/nr_compat/shim.so to recreate this unsupported runtime. Run screen repeatedly (3 mixtures per invocation) until 1440 rows. Run wrr_check.py for SNR 0,5,10 and shard 0,1,2,3 (once each; output appends). All individual outputs and summaries supplied. Original model weights and corpus not included.
