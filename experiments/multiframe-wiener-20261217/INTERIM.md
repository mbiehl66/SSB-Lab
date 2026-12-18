# Interim multi-frame Wiener results — 2026-12-18

Recovered from the conversation artifact nr_multiframe/summary.csv, not a new execution. 95 case-method observations represented by aggregate rows; fresh ASR count and raw waveform parity cannot be verified from the available summary. No raw observations or exact current experiment source recovered. No production change. No active/background run. No complete weighted WRR comparison: some conditions have 3 speakers (68 words), others 2 (43 words), standalone controls 1 (23 words). Do not combine these as matched cohorts without underlying data. Sibilant metric is a high-frequency-dominated speech-frame proxy, not phoneme-specific recognition; standalone controls are not speaker-matched to the pooled baseline in the available summary. Baseline is the earlier reconstructed reference, not independently verified production code.

The following compact transcription preserves all available aggregate rows (rounded acoustic measures to 4 decimals; see original CSV in conversation for full precision). N/S/D/I are counts; WRR=100*(N-S-D)/N; WER includes I. sib_att and sib_out_snr in dB.

```csv
method,snr,cases,N,S,D,I,noise_att,speech_att,snr_gain,sib_frames,sib_att,sib_out_snr
base,-10,3,68,37,25,7,18.2811,7.0137,11.2674,195,9.1833,-0.4058
base,-5,3,68,35,4,13,15.3650,3.6799,11.6851,195,5.5871,5.1679
base,0,3,68,18,0,4,12.1599,2.0380,10.1219,195,3.2033,8.5091
base,5,2,43,3,0,0,9.0972,1.4640,7.6332,152,1.9436,10.7657
base,10,2,43,3,0,0,6.8460,1.0272,5.8188,152,0.9254,14.1273
direct3,-10,1,23,20,3,0,14.3652,8.3945,5.9707,94,11.7461,-8.4502
direct3,-5,1,23,12,0,6,12.1203,4.6847,7.4356,94,7.7654,-1.3127
direct3,0,1,23,3,0,1,9.9567,2.7408,7.2159,94,4.9049,4.4054
direct3guard,-10,1,23,22,0,4,15.7694,8.4485,7.3210,94,13.5766,-5.8482
direct3guard,-5,1,23,16,0,10,13.3846,4.7087,8.6759,94,7.8244,2.7557
direct3guard,0,1,23,4,0,1,11.0095,2.7506,8.2589,94,4.6569,7.6478
mf2,-10,3,68,54,11,34,16.0046,6.6591,9.3455,195,8.6770,-3.3516
mf2,-5,3,68,30,8,7,14.1440,3.5172,10.6268,195,5.4022,3.3308
mf2,0,2,43,9,1,2,11.8278,2.3221,9.5058,152,4.0057,7.1563
mf2,5,2,43,4,0,0,8.8909,1.3890,7.5019,152,1.8971,10.5490
mf2,10,2,43,2,0,0,6.8084,0.9655,5.8429,152,0.8966,14.0801
mf3,-10,3,68,32,29,0,14.2857,6.5052,7.7806,195,8.6585,-5.1074
mf3,-5,3,68,31,8,8,12.9854,3.4662,9.5191,195,5.4153,2.0036
mf3,0,2,43,7,1,2,11.1778,2.2885,8.8893,152,4.0063,6.4025
mf3,5,2,43,3,0,0,8.6025,1.3636,7.2389,152,1.8888,10.2285
mf3,10,2,43,2,0,0,6.6891,0.9419,5.7471,152,0.8882,13.9445
mf3guard,-10,3,68,27,39,5,15.8553,6.5485,9.3068,195,9.1652,-0.8070
mf3guard,-5,3,68,35,6,12,14.0985,3.4821,10.6164,195,5.5842,4.9673
mf3guard,0,2,43,6,0,1,11.8778,2.2977,9.5801,152,4.0998,7.8119
mf3guard,5,2,43,4,0,0,8.9602,1.3699,7.5903,152,1.9388,10.7552
mf3guard,10,2,43,2,0,0,6.8618,0.9469,5.9150,152,0.9209,14.1405
mf5,-10,3,68,27,38,158,13.5946,6.3114,7.2832,195,8.4461,-5.3316
mf5,-5,3,68,32,8,8,12.4908,3.3851,9.1057,195,5.3561,1.7361
mf5,0,2,43,10,4,1,10.8905,2.2439,8.6465,152,3.9937,6.2206
mf5,5,2,43,3,0,0,8.4856,1.3360,7.1496,152,1.8802,10.1771
mf5,10,2,43,2,0,0,6.6617,0.9218,5.7400,152,0.8793,13.9617
oracle,-10,3,68,21,9,2,17.3908,2.1883,15.2025,195,3.1549,3.6226
oracle,-5,3,68,12,0,1,15.3679,1.2171,14.1508,195,1.9891,6.9243
oracle,0,3,68,7,0,0,13.1696,0.6404,12.5292,195,1.1623,9.6314
oracle,5,2,43,1,0,0,10.6937,0.3431,10.3506,152,0.6787,11.8497
oracle,10,2,43,2,0,0,8.7107,0.1624,8.5483,152,0.3231,14.9453
oracle_mf3,-10,3,68,37,3,10,15.8032,3.0844,12.7187,195,5.2374,1.5562
oracle_mf3,-5,3,68,14,3,3,13.0361,1.7403,11.2958,195,3.3562,5.6494
oracle_mf3,0,2,43,7,1,1,9.9887,1.0173,8.9713,152,2.4549,8.4555
oracle_mf3,5,2,43,5,1,0,7.4371,0.5144,6.9227,152,1.2785,11.5210
oracle_mf3,10,2,43,3,0,0,5.3107,0.2517,5.0590,152,0.6128,14.6332
scalar_wiener,-10,1,23,21,0,5,15.7345,8.8298,6.9047,94,11.8318,-6.5357
scalar_wiener,-5,1,23,13,0,7,13.0041,4.9287,8.0754,94,7.7640,0.2380
scalar_wiener,0,1,23,6,0,0,10.4958,2.8923,7.6035,94,4.9192,5.4771
```

Low-SNR mf3 gains one recovered word at -10 and ties baseline at -5, but component SNR gain is 3.49/2.17 dB worse. Sibilant proxy output SNR is 4.70/3.16 dB worse, despite slightly lower speech attenuation. mf5 has 158 insertions at -10 vs baseline 7. Oracle mf3 loses to scalar oracle at both complete low-SNR anchors. Current evidence does not support adopting any Wiener configuration. Next recover source/raw rows or reconstruct transparently, complete the matched grid, examine covariance conditioning and sibilant-specific output SNR, and compute fixed-weight WRR only with all required anchors. No claim of target DSP validation.
