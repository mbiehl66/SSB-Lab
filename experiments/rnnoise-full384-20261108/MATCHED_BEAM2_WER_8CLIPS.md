# Full-width RNNoise matched beam-2 WER — 8 November 2026

**Study status:** completed, reproducible exploratory evaluation of the 2.88M-parameter RNNoise-topology model against raw audio and DPDFNet-2. Five methods were scored on identical test audio: raw, DPDFNet-2, full RNNoise with 5-s BPTT (245 updates), full RNNoise with 20-s BPTT (245 updates), and full RNNoise with 20-s BPTT continued to 320 updates. **The RNNoise variants use custom non-native 8 kHz features and were initialized from scratch, not stock Xiph RNNoise.** The 320-update network had only 124 updates under 20-second backpropagation.

## Protocol

Eight speaker-disjoint LibriSpeech test-clean speakers (1089, 1188, 121, 1221, 1284, 1320, 1580, 1995), complete 23.35–38.425-second passages, 562 reference words per SNR × QSB cell. Speech and Gaussian noise are 280–3100 Hz bandlimited and converted to 8 kHz. Noise waveform is fixed for each speaker across processors, SNRs and QSB settings. Occasional smooth simulated QSB fades are applied to speech only. Four seconds of noise-only lead is processed by all denoisers and removed before ASR.

**ASR:** supplied Faster-Whisper base.en, beam=2, English, temperature=0, no VAD, no prompt carryover, resampling 8→16 kHz. WER=(substitutions+deletions+insertions)/reference words. Raw means no suppression beyond voice-band-limited receiver simulation. DPDFNet uses supplied `dpdfnet2_8khz(1).onnx`; **not verified to be preferred continuity-trained model 05**.

Each cell contains eight clips; headline WER pools seven after removing that processor's single highest-per-clip WER. Because this breaks strict matching, **both full-eight and common raw-worst-clip exclusion scores were also computed**. Per-clip references, hypotheses, S/D/I, hashes and run scripts reside in the downloadable research archive.

## Primary WER (%), exclude own worst of eight

| SNR dB | Test QSB | Raw | DPDFNet | RN 5s/245 | RN 20s/245 | RN 20s/320 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 | No | 156.0 | 104.2 | 120.3 | 117.4 | **103.3** |
| −10 | Yes | 118.5 | **109.3** | 118.3 | 146.1 | 150.2 |
| −5 | No | 83.7 | **74.0** | 107.3 | 88.2 | 87.5 |
| −5 | Yes | 104.9 | **75.0** | 122.6 | 99.0 | 88.6 |
| 0 | No | 48.7 | **44.6** | 59.1 | 62.9 | 65.8 |
| 0 | Yes | 53.6 | **48.2** | 64.4 | 68.1 | 64.7 |

## All-eight WER (%) — no exclusion

| SNR dB | Test QSB | Raw | DPDFNet | RN 5s/245 | RN 20s/245 | RN 20s/320 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 | No | 176.9 | 125.4 | 130.8 | 131.5 | **113.7** |
| −10 | Yes | 141.3 | **129.4** | 139.3 | 164.9 | 171.4 |
| −5 | No | 87.0 | **76.0** | 118.7 | 90.6 | 88.3 |
| −5 | Yes | 117.8 | **76.9** | 142.7 | 120.6 | 110.5 |
| 0 | No | 51.4 | **48.4** | 63.2 | 64.8 | 68.0 |
| 0 | Yes | 56.2 | **50.7** | 68.0 | 70.8 | 66.4 |

## Strictly paired: exclude the same raw-worst speaker across processors

| SNR dB | Test QSB | Raw | DPDFNet | RN 5s/245 | RN 20s/245 | RN 20s/320 |
|---:|:---:|---:|---:|---:|---:|---:|
| −10 | No | 156.0 | **104.2** | 132.5 | 132.3 | 115.9 |
| −10 | Yes | **118.5** | 135.2 | 144.0 | 169.9 | 178.8 |
| −5 | No | 83.7 | **74.6** | 114.3 | 87.7 | 87.5 |
| −5 | Yes | 104.9 | **77.2** | 152.1 | 127.7 | 115.9 |
| 0 | No | 48.7 | **46.7** | 61.9 | 63.5 | 67.3 |
| 0 | Yes | 53.6 | **48.2** | 66.7 | 69.0 | 64.1 |

## Interpretation

- DPDFNet remains the leading tested denoiser at −5 and 0 dB under **all three reporting rules**. Under the headline per-processor trim, RN 20s/320 edges DPDF by 0.9 pp at −10 dB without QSB; that advantage **reverses on paired/common exclusion**, so no reliable superiority is established.
- With **matched initial weights, AdamW state, training passages and 245 total updates**, switching to full 20-second BPTT from five seconds reduced WER at −5 dB (untrimmed −28.1 pp without QSB, speaker-cluster bootstrap 95% interval −53.6 to −7.4 pp; −22.1 pp with QSB, interval −57.4 to +0.7 pp). It **did not** improve at 0 dB; the −10 dB QSB result also deteriorated.
- The extra 75 full-context updates, from 245 to 320 total, helped some noise/SNR cells and worsened others. This is **not a monotonic or converged WER learning curve**.
- RN 20s/320 minus DPDF on all eight: at 0 dB +19.6 pp without QSB and +15.7 pp with QSB; at −5 dB +12.3 pp without QSB and +33.6 pp with QSB.
- **Stock pretrained RNNoise was not reevaluated.** Its native library/weights were not present in accessible offline files, and no package-network access was available. Older two-speaker **beam=5** scores in [RNNoise pilot](../rnnoise-ssb-trained-20261107/REPORT.md) are **not comparable** to these beam=2 eight-speaker results.
- High ASR WER, frequently greater than 100%, includes Whisper hallucinated insertion bursts. Independent human listening validation and actual radio reception remain untested. Output-level normalization was not performed. Only eight speaker clusters and fixed noise seeds; exploratory, not production-certifying.

**Operational decision:** keep DPDFNet-2 as the primary research baseline, especially at −5 and 0 dB. Do not deploy these undertrained non-native RNNoise-topology weights. The 20-second gradient horizon remains a candidate for further study in a properly scaled native RNNoise experiment.

**Primary dependencies:** source archives, PyTorch, `dpdfnet==0.6.0`, `faster-whisper==1.2.1`, and the separate checkpoint package. Project protocol: [20-s BPTT correction](BPTT20_CORRECTION.md). Upstream architecture: https://github.com/xiph/rnnoise/blob/main/torch/rnnoise/rnnoise.py .
