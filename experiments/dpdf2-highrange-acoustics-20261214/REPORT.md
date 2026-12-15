# DPDFNet-2 high-range acoustic pilot — 2026-12-14

Completed locally. Exact app model verified against main Git tree: `app/SSB_Speech_Lab_v4_2_0/ssb/suppression/neural/models/dpdfnet2_highrange_step25.onnx`, Git blob e52271a4568712ca1cd726f54c2d8c2d1641836a, SHA-256 dd8d4a8cf05140eb73f33d493c03d22fb791e96825387c1716093b39dbcd3410, 10188301 bytes. Extracted from archived SSB_Speech_Lab_v4_2_1_DPDFNet_Model_Choice.zip; no substituted model. No production changes.

## Method
Local CPU PyTorch 2.10.0+cpu, NumPy 2.3.5; ONNX Runtime unavailable and network DNS failed. Interpreted all exported ONNX operators with PyTorch, including exact ONNX GRU z/r/h to PyTorch r/z/n gate reordering and linear-before-reset, and recurrent state initialization from ONNX metadata. Native 16 kHz 320-sample Vorbis window, hop 160, FFT/OLA following app native stream. Identity OLA maximum sample error <1e-6 after first half-window. Fixed graph delay from clean cross-correlation 640 samples (40 ms), clean SI-SDR 32.6341 dB after warmup. No independent ORT numerical parity verification possible; consider results provisional.

Clean source test_5105_28241_0000.flac from archived DPDFNet2_Parallel_Chromebook_Testkit.zip, SHA-256 316f06b0d77c1228fd233c89cf2644694ef378048aa2146e03cdadd874f6fc9d. One speaker 5105, source seconds 8–16; bandpass 300–3100 Hz sixth-order Butterworth SOS causal; 2 s noise-only prefix, 3 s speech context, 5 s scored speech, 2 s noise-only tail. Noise seed 20261214, same realization at all SNRs. Speech scaled to 0.05 RMS in scored interval; noise scaled to target SNR; shared peak scaling if needed. Fresh recurrent state for each mixture. No wet/dry blend, output gain normalization, AGC, or cap. Noise attenuation measured in seconds 1–2 and 11–12 (input/output RMS power ratio), with fixed delay compensation. SI-SDR measured over seconds 5–10; improvement is relative to measured input SI-SDR. SI-SDR includes speech distortion and is not interchangeable with component-based SNR gain. Projected speech attenuation is based on fitted scalar gain, not clean component separation.

## Observations (all 5 completed SNRs)
| Input SNR dB | Weight | Noise prefix attenuation dB | Noise tail attenuation dB | Input SI-SDR dB | Output SI-SDR dB | SI-SDR improvement dB | Projected speech attenuation dB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| -10 | .10 | 21.8238325409 | 24.5529781877 | -9.8315094558 | 0.6073252770 | 10.4388347328 | 2.0531440278 |
| -5 | .325 | 23.7208615719 | 29.3702594202 | -4.9047769453 | 5.1613072432 | 10.0660841885 | -0.6408623092 |
| 0 | .325 | 25.4319510338 | 28.7263413761 | 0.0537485953 | 8.6122622121 | 8.5585136168 | -1.6108217921 |
| 5 | .20 | 27.4223222073 | 28.0216282342 | 5.0303385028 | 11.8163529516 | 6.7860144488 | -2.0178339318 |
| 10 | .05 | 26.9271450148 | 26.6883952658 | 10.0171462709 | 15.1237821526 | 5.1066358818 | -2.2271742175 |
| Weighted dB average | 1 | 24.9878690432 | 28.2754384877 | -1.0528101452 | 7.6566022986 | 8.7094124439 | -1.0414084274 |

These are weighted arithmetic means of dB values using the agreed WRR SNR weights, not pooled energy ratios. No WRR/ASR was performed. Comparisons with previously measured NR5 reconstruction (4.09 dB component SNR gain) or optimized hybrid spectral (8.79 dB component SNR gain) are indicative only: different metrics, speech material, and noise seeds. Only one speaker/segment and one seed, not a matched three-arm test. An initial concurrent invocation completed four cells but timed out before +10; reran +10 individually and retained the four completed observations. Second segment was not executed. No statistical significance claim. No hardware measurements. No external inference.
