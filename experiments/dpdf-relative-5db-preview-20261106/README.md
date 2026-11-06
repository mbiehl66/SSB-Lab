# SSB Speech Lab — relative 5 dB consonant protection

Open **`long_listening/index.html`** to listen offline. Choose speaker and SNR, then switch between original noisy audio, unchanged low suppression, 5 dB less suppression during each detected event, and 10 dB less suppression during the event. All versions have the same duration and loudness calibration. Buttons jump to individual spoken passages.

Read `REPORT.md` for the full methods, two WER comparisons, their limitations, and event-level audio metrics. `summary.csv` provides the pooled results. `pilot_results/results.csv` and `long_results.csv` retain each reference transcript and ASR hypothesis.

Steady ceilings: **15 dB at −5 dB SNR** and **20 dB at 0 dB SNR**. The relative 5 dB versions briefly use **10** and **15 dB**, respectively. Look-ahead is 120 ms; event protection is 80 ms with 7 ms fades. These are experimental post-model suppression floors, not native DPDF attack parameters.

The 5 dB design has not achieved a reliable WER improvement or been approved for live use. This package includes reproducibility code but not the proprietary/large pretrained ASR and ONNX models or LibriSpeech originals. No application presets were modified.