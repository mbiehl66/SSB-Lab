# Matched QSO waveform validation — 2026-11-25

Completed locally: 4 simulated 3-turn QSOs, 6 LibriSpeech test-clean speakers, 202 reference words per chain, 96 matched speech decodes plus 16 quiet-tail decodes. Known earlier tuning/validation speakers excluded; independent model-training split not established. Furnace Noise 1.mp4, Solar noise 1a.mp4, seeded bandlimited Gaussian, fluorescent tube with electronic starter from RFI Samples.zip. Nominal strong/weak SNR respectively +5/-5, 0/-10, 0/-15, +5/-10 dB. 4 s lead-in, 2 s/.7 s gaps, 7 s tail; common +3 dB gain, strong RMS .05. 250–2950 Hz bandpass, 8 kHz analysis. CF independent live-probe reproduction 70/70 mask/spectral, no Wiener. Original DPDFNet-2 8 kHz (40 ms delay compensation), v7 CNN-GRU with 128-frame rolling histories, actual frozen JS regulators. No special combs/blankers, no production audible CF parity, no live timing validation. Whisper supplied checkpoint int8 beam 1, English, VAD disabled, turn +/-300 ms, clip +/- .985. No tuning on these results.

| Path | Correct | WER errors | WRR % | WER % |
|---|---:|---:|---:|---:|
| raw | 78 | 162 | 38.61 | 80.20 |
| raw speech gain | 84 | 142 | 41.58 | 70.30 |
| CF only | 92 | 139 | 45.54 | 68.81 |
| CF speech gain | 87 | 139 | 43.07 | 68.81 |
| CF complete baseline | 86 | 143 | 42.57 | 70.79 |
| CF complete candidate | 89 | 143 | 44.06 | 70.79 |
| DPDF only | 127 | 96 | 62.87 | 47.52 |
| DPDF speech gain | 126 | 97 | 62.38 | 48.02 |

Weak speech: raw 6/68; CF only 19/68; CF complete 13/68; candidate 15/68; DPDF 29/68; DPDF+gain 30/68. All paths 0/17 at Gaussian -15 dB. Candidate reduced weak-speech frames attenuated >3 dB from 133/852 to 58/852, all gain from Gaussian -15 dB; onset loss 8/16 to 0/16. Late tail pause attenuation baseline/candidate (dB relative to CF speech gain): furnace 37.13/.01; solar 34.80/.02; Gaussian 35.21/3.57; fluorescent 7.28/1.63. Noise-only ASR 4 x 4 s, inserted words raw 1, CF gain 14, full baseline 3, candidate 7. Not confirmed hallucination without human screening. Candidate not recommended: sacrifices pause attenuation without compelling recognition benefit. Actual normalized waveforms clipped at +/- .985 in ASR: CF gain paths 5362 samples, DPDF gain 6848, raw gain 1447; filter-only paths none. Cannot attribute WER differences solely to gain or clipping. DPDF-only strongest on recorded RFI; CF complete stronger on Gaussian case.

Sources: 7176-92135-0045, 1995-1836-0008, 1284-1181-0008, 5142-36377-0024, 8455-210777-0017, 4446-2271-0014. Same sets repeated across two cases each. Four-case noise/SNR design confounded; no statistical generalization. Local archive SSB_QSO_Waveform_Validation_20261125.zip contains run.py, actual JS replay, model hashes, all 112 hypotheses, four sample/frame NPZ caches and full breakdowns. This commit preserves summary evidence only; no application changes. Next DPDF full QSO vs DPDF alone, headroom-aware speech gain and more independent cases; live parity still outstanding.
