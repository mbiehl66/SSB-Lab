# Causal context, dial-linked specialists and energy-weighted mask loss (2026-12-17)

100 new local ASR evaluations: four test speakers 4077/5105/7021/3729, 87 reference words at each of five anchors, five configurations; 8 further fresh recognition parity checks of parent experiment at 0 dB, all waveform hashes, transcripts and counts identical. Test speakers disjoint from parent estimator test set and training/validation sets; some used in earlier project experiments. Second eligible utterance when available, new noise seed 20261220+speaker. Reconstructed FFT256/hop64 8 kHz reference, NOT latest full adaptive gate/limited512 or stock 7300 NR. Same stationary bandlimited Gaussian noise, no real RF/QSB. No statistical inference. Original model/tokenizer hashes verified. Same ASR settings (CPU int8 beam2 temp0 no VAD/previous text); unsupported Python3.13/CT2 4.8.5 cp312 shim, literal replacement of 91 occurrences of 3.12 in extension; parity check reduces cross-run concerns at 0 dB only.

300,000 sampled training bins from 10 dev speakers (two noise realizations), 30,000 validation bins from two separate dev speakers (one realization). Correlated bins. 18-16-8-1 ReLU MLP, 449 parameters; six causal context features added (adjacent local SNR, 17-bin average, 32/96 ms lag, EMA abs 4-frame change). Context ordinary oracle mask MSE, energy model weighted MSE by square root of relative clean+noise power clipped .1–10, specialist separate networks for -10/-5, 0, +5/+10 selected by matched manual dial anchor (not an automatic SNR estimator). AdamW 18 epochs, select lowest validation objective. Context validation MSE .02663193, energy .02656697, specialists .01688789/.02508216/.03710715 (different anchors, not directly comparable); previous validation MSE from different samples/seeds. Inference 4.77 MMAC/s, 1796 bytes coefficients per model plus shared 772-byte LUT, 5388 bytes for all three specialists before LUT exceeds initial 4KB model budget. C host parity on 2000 synthetic vectors per model max error .00016931. No new feature lookahead beyond existing STFT; feature cost and TI execution unmeasured. No dial monotonicity check, no larger architecture sweep, no diverse noise/fading training in this round.

Weights .10/.325/.325/.20/.05 at -10/-5/0/+5/+10. WRR excludes insertions; WER includes insertions.

|method|WRR %|WER %|noise att dB|speech att dB|SNR gain dB|mask MSE|
|---|---:|---:|---:|---:|---:|---:|
|base|54.683908|47.413793|12.633661|2.201130|10.432531|.039029|
|previous|53.160920|48.505747|12.683489|1.756796|10.926693|.025171|
|context|53.879310|47.959770|12.851892|1.796735|11.055157|.024656|
|energy|51.264368|51.206897|12.777075|1.686085|11.090989|.024622|
|specialist|50.632184|49.971264|13.162919|1.967389|11.195531|.024881|

Recovered words / insertions, N=87 each:
```csv
snr,base,previous,context,energy,specialist
-10,7/0,10/6,12/1,10/0,11/0
-5,31/3,24/1,25/3,27/4,24/1
0,56/2,58/1,58/1,49/2,50/0
5,74/1,73/1,74/1,74/1,74/1
10,76/0,80/0,78/0,82/0,82/0
```

Previous model pooled over two test cohorts, 180 words per anchor: WRR 48.888889 vs base 47.416667 (+1.472222 pp); at 0 dB 112/180 vs93/180 (+10.5556 pp); at -5 40/180 vs49/180. Context at +5 same 74/87 recovered with +2.179 dB noise attenuation, at +10 78/87 vs76/87 with +3.089 dB noise attenuation. No candidate improves weighted WRR on new cohort. Do not promote; next focus on -5 dB, predeclare dial-linked hybrid and validate independently, restore exact production candidate. No equivalence claim. Complete local source, trained weights, C kernels, observations, parity, summaries, and reproducibility scripts in conversation archive nr_context_estimator_source.zip and local Git bundle, commit 6c15165b3b8d67e13b976741beb45b0d78fdef2d. GitHub contains this report, not the full bundle. No production changes.