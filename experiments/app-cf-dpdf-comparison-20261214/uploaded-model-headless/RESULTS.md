# Completed measured pilot

All 100 planned unique observations completed (4 speakers × 5 SNRs × 5 filter configurations; 105 reference words per SNR/525 per method). See PROTOCOL.md for source and method. No production code changes.

| Method | Weighted WRR (%) | Weighted WER (%) | Weighted noise attenuation (dB) | Weighted SI-SDR improvement (dB) |
|---|---:|---:|---:|---:|
| NR off | 54.333333 | 53.238095 | 0 | 0 |
| CF 3 | 60.428571 | 50.047619 | 0.374308 | 3.946483 |
| CF 7 | 61.619048 | 42.190476 | 0.648189 | 5.383194 |
| DPDF-2 | 62.238095 | 42.285714 | 20.039268 | 10.473174 |
| DPDF-8 | 66.333333 | 40.619048 | 18.651838 | 10.883388 |

DPDF-8 has the highest weighted WRR in this small pilot; CF 7 is 0.619 pp below DPDF-2 and 4.714 pp below DPDF-8. Neural noise reduction and SI-SDR gains are much larger than CF. At -5 dB the two neural filters outperform CF; at 0 dB CF 7 has the highest WRR. No statistically reliable superiority claim from four speakers. CF noise attenuation is measured early in a 4 s noise preamble, not fully settled. Median concurrent wall time per complete audio input: CF3 3.407 s, CF7 2.533 s, DPDF2 21.544 s, DPDF8 46.435 s. These are not native app runtime measurements because concurrency and ONNX runtime differ from the app's converted-weight engine. No GUI, transport, optional neural softening, output ALC or real RF/RFI tests. No direct comparison to prior absolute WRR with a different ASR decoding protocol. 
