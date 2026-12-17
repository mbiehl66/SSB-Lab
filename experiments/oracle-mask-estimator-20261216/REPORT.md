# Oracle-mask estimator experiment — 2026-12-16

Experimental only; no production changes. 8 kHz, FFT256, hop64, 90 bins in 300–3100 Hz. Reconstructed spectral reference identical on 15 historical baseline parity cases; NOT the complete calibrated production implementation or IC-7300 stock NR. Four test speakers (5142,4446,8455,4970), speaker-disjoint from training and validation; one utterance and one bandlimited Gaussian noise realization per speaker, 93 reference words per SNR. Five anchors -10/-5/0/+5/+10 weighted .10/.325/.325/.20/.05. 140 unique local ASR evaluations. WRR=(N-S-D)/N; WER includes insertions. Local Whisper base.en, faster-whisper CPU int8, beam2, temp0, no VAD, no previous text; same previously used unsupported Python/CT2 compatibility shim. Evaluation resumed after interruption with one rather than two ASR threads for remaining shards. No statistical inference or hardware validation.

Training: 250,000 sampled time-frequency bins from ten development speakers; 50,000 validation bins from two separate speakers. Correlated observations. Oracle target clipped power ratio |S|²/(|S|²+|N|²) in [.1,1]. No oracle knowledge enters candidate features; normalization learned on training only. 12 inputs: instantaneous bin, smoothed bin, local3, local9, history local3, rise local3, bin contrast, phase coherence, broadband, frequency, local contrast, broadband rise. Squared loss, AdamW, 20 epochs; select lowest validation MSE. Linear sigmoid model (13 parameters); quadratic sigmoid model (34 parameters; 12 original, 12 squares, 9 interactions); ReLU MLP (12-16-8-1; 353 parameters); fixed 50% blend of MLP and reference mask. Same reference outside band; gain smoothing .4. No additional feature lookahead beyond baseline STFT. Direct estimator not calibrated to 15 dial settings. Native C inference with folded normalization, 193-point sigmoid LUT; host numerical parity on 2,000 generated vectors per model only (maximum gain error <.000170). Inference MAC/s only: 0.135, 0.37125, 3.69 million, excluding features. Coefficient storage 52/136/1412 bytes; shared LUT 772 bytes. No TI timing or full feature extraction port.

Validation MSE: linear .03368246182799339, quadratic .031123515218496323, micro .02818835899233818.

## Weighted results

| method | WRR % | WER % | noise att dB | speech att dB | SNR gain dB | mask MSE |
|---|---:|---:|---:|---:|---:|---:|
| raw |33.602151|85.725806|0|0|0|.710471|
| base |40.618280|62.258065|12.817274|2.903753|9.913521|.040052|
| linear |42.177419|63.763441|12.314371|3.282635|9.031736|.030769|
| quadratic |44.112903|61.935484|12.013625|2.286423|9.727202|.028740|
| micro |44.892473|61.397849|12.625221|2.118422|10.506799|.025847|
| micro_blend |44.811828|61.451613|12.831202|2.528377|10.302826|.029851|
| oracle |88.064516|14.543011|13.709615|.882830|12.826785|0|

Recovered words / insertions, 93 reference words per cell:
```csv
snr,raw,base,linear,quadratic,micro,micro_blend,oracle
-10,0/131,6/1,4/6,2/1,5/9,4/0,61/8
-5,6/8,18/1,15/2,18/5,16/3,19/5,75/5
0,36/3,37/4,46/9,49/8,54/9,52/10,87/0
5,67/6,76/4,75/6,75/6,72/5,71/4,93/0
10,84/2,82/3,80/3,81/2,82/1,80/3,91/0
```

Micro improves weighted WRR by 4.27419 points and SNR gain by 0.59328 dB; improvement concentrated at 0 dB, with modest losses at -10/-5/+5. Insertions 13 to 27 unweighted, despite improved weighted WER. Do not promote. Next recover latest exact spectral reference, train on diverse SNR/noise/fading with neighboring context, compare on new speakers and calibrate levels using validation only. SNR-selective use is a hypothesis.

Complete source, trained weights, C kernels, raw 140 observations, hashes, training history, parity and timing results in local Git bundle and source ZIP supplied in conversation; local commit bdc4bb86e9f857699cd796ccc473ab70de5af395. Source audio and Whisper model are external dependencies. GitHub contains this experiment report, not the full local bundle.
