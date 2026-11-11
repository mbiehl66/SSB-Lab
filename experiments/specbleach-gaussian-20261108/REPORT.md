# libspecbleach 0.4.1 vs DPDFNet — speaker-disjoint confirmation

Generated from the result CSVs by `report_specbleach.py`; every cell is
matched across the compared conditions (same clip, SNR, noise seed).

### Confirmation, beam=5 (56 matched cells)

| Condition | -10.0 dB | -7.5 dB | -5.0 dB | -2.5 dB | +0.0 dB | +2.5 dB | +5.0 dB |
|---|---|---|---|---|---|---|---|
| DPDFNet-2 | 101.23 | 104.54 | 83.08 | 68.46 | 54.31 | 41.69 | 28.62 |
| DPDFNet-8 | 104.85 | 100.77 | 74.85 | 62.00 | 52.31 | 36.62 | 26.15 |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | 111.31 | 111.00 | 111.23 | 110.38 | 61.77 | 47.31 | 32.77 |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | 128.77 | 117.08 | 125.69 | 107.92 | 62.85 | 48.62 | 33.31 |
| Raw | 118.54 | 144.77 | 130.69 | 86.08 | 63.54 | 46.69 | 34.85 |

| Condition | S | D | I | WER | first-word | clips>50 ins |
|---|---|---|---|---|---|---|
| DPDFNet-2 | 5140 | 199 | 926 | 68.85 | 0.82 | 2 |
| DPDFNet-8 | 4653 | 216 | 1079 | 65.36 | 0.89 | 4 |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | 5607 | 277 | 1731 | 83.68 | 0.73 | 12 |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | 5667 | 239 | 2209 | 89.18 | 0.73 | 15 |
| Raw | 5608 | 538 | 1981 | 89.31 | 0.75 | 13 |

### Trimmed evaluation: 8 samples per bucket, worst sample dropped

Each bucket is 2 clips x 4 noise seeds = 8 samples; the single worst sample
(highest sample WER) is discarded and the remaining 7 are pooled.

| Condition | -10.0 dB | -7.5 dB | -5.0 dB | -2.5 dB | +0.0 dB | +2.5 dB | +5.0 dB |
|---|---|---|---|---|---|---|---|
| DPDFNet-2 | 98.25 (7/8) | 97.81 (7/8) | 81.12 (7/8) | 66.96 (7/8) | 52.62 (7/8) | 41.08 (7/8) | 27.94 (7/8) |
| DPDFNet-8 | 96.07 (7/8) | 92.48 (7/8) | 72.81 (7/8) | 60.75 (7/8) | 50.87 (7/8) | 36.07 (7/8) | 25.55 (7/8) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | 100.61 (7/8) | 106.29 (7/8) | 102.74 (7/8) | 101.40 (7/8) | 60.93 (7/8) | 46.07 (7/8) | 31.65 (7/8) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | 120.80 (7/8) | 113.64 (7/8) | 115.30 (7/8) | 96.77 (7/8) | 62.07 (7/8) | 47.55 (7/8) | 32.27 (7/8) |
| Raw | 111.32 (7/8) | 137.06 (7/8) | 122.20 (7/8) | 81.99 (7/8) | 61.63 (7/8) | 45.63 (7/8) | 34.53 (7/8) |

### Paired differences vs DPDFNet-8 (beam=5)

| Comparison | SNR | ΔWER (pp) | 95% CI | method |
|---|---|---|---|---|
| DPDFNet-2 | -10.0 | -3.62 | [-24.25, +16.35] | paired t (n=8 cells) |
| DPDFNet-2 | -7.5 | +3.77 | [-15.63, +23.09] | paired t (n=8 cells) |
| DPDFNet-2 | -5.0 | +8.23 | [+3.68, +12.86] | paired t (n=8 cells) |
| DPDFNet-2 | -2.5 | +6.46 | [+2.52, +10.65] | paired t (n=8 cells) |
| DPDFNet-2 | +0.0 | +2.00 | [-3.57, +7.78] | paired t (n=8 cells) |
| DPDFNet-2 | +2.5 | +5.08 | [+1.22, +9.16] | paired t (n=8 cells) |
| DPDFNet-2 | +5.0 | +2.46 | [-0.24, +5.22] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | -10.0 | +6.46 | [-10.26, +22.23] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | -7.5 | +10.23 | [-15.21, +34.54] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | -5.0 | +36.38 | [+10.33, +62.21] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | -2.5 | +48.38 | [+20.84, +77.00] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | +0.0 | +9.46 | [+3.87, +14.68] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | +2.5 | +10.69 | [+6.00, +15.65] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | +5.0 | +6.62 | [+2.07, +11.35] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | -10.0 | +23.92 | [+5.87, +41.28] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | -7.5 | +16.31 | [-0.94, +33.26] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | -5.0 | +50.85 | [+21.43, +81.03] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | -2.5 | +45.92 | [+15.45, +77.29] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | +0.0 | +10.54 | [+5.80, +14.97] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | +2.5 | +12.00 | [+6.88, +17.36] | paired t (n=8 cells) |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | +5.0 | +7.15 | [+3.07, +11.35] | paired t (n=8 cells) |
| Raw | -10.0 | +13.69 | [-21.68, +46.12] | paired t (n=8 cells) |
| Raw | -7.5 | +44.00 | [+1.36, +84.91] | paired t (n=8 cells) |
| Raw | -5.0 | +55.85 | [+28.42, +83.16] | paired t (n=8 cells) |
| Raw | -2.5 | +24.08 | [+13.37, +35.48] | paired t (n=8 cells) |
| Raw | +0.0 | +11.23 | [+8.08, +14.59] | paired t (n=8 cells) |
| Raw | +2.5 | +10.08 | [+6.22, +14.21] | paired t (n=8 cells) |
| Raw | +5.0 | +8.69 | [+6.50, +11.11] | paired t (n=8 cells) |

### Decision gate

Band = 0 ± 2.5 dB. Requirement: positive gain vs DPDF at every band SNR,
no >2 pp regression at any SNR, stable low-SNR insertions.

Gate uses the trimmed (8 samples, worst dropped) pooled WER.

| Candidate | band gains (pp) | max regression (pp) | low-SNR stable | verdict |
|---|---|---|---|---|
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | -40.65, -10.05, -9.99 | +40.65 | no | does not qualify |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | -36.01, -11.19, -11.48 | +42.48 | no | does not qualify |

### Noise-only attenuation

| Condition | attenuation (dB) | burst ratio |
|---|---|---|
| DPDFNet-8 | -62.66 | 2386.83 |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.30 | -15.49 | 2.15 |
| specbleach gain 0.100 (-20 dB), supp 0.50, mask 0.60 | -15.07 | 2.15 |
| Raw | +0.00 | 1.16 |

### Latency and throughput (this host)
```
libspecbleach libspecbleach 0.4.1
default 20 ms        latency  520 samples =  65.0 ms  frame 160 hop 40 fft 160  RTF 0.083
low-latency 20 ms    latency  160 samples =  20.0 ms  frame 160 hop 20 fft 160  RTF 0.183
40 ms frame          latency  720 samples =  90.0 ms  frame 320 hop 80 fft 320  RTF 0.058
```

### Frozen configurations

```json
{
  "selection_stage": "development speakers, 0 dB, beam=1, 40 s scored windows",
  "clips_used": [
    "test_121_121726_0000",
    "test_1221_135767_0001",
    "test_1284_134647_0000"
  ],
  "ranking": {
    "unprocessed": 60.25,
    "dpdfnet2": 61.48,
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.0": 55.74,
    "specbleach:reduction_gain=0.056,suppression_strength=0.5,masking_depth=0.0": 60.25,
    "specbleach:reduction_gain=0.178,suppression_strength=0.5,masking_depth=0.0": 57.38,
    "specbleach:reduction_gain=0.1,suppression_strength=0.8,masking_depth=0.0": 61.07,
    "specbleach:reduction_gain=0.1,suppression_strength=0.2,masking_depth=0.0": 60.66,
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.3": 54.92,
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.6": 54.51,
    "specbleach:reduction_gain=0.178,suppression_strength=0.3,masking_depth=0.3": 63.93,
    "specbleach:reduction_gain=0.056,suppression_strength=0.8,masking_depth=0.3": 58.61,
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.3,smoothing_mode=1": 119.67,
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.3,whitening_factor=0.3": 59.43,
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.3,aggressiveness=0.5": 54.92,
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.3,aggressiveness=-0.5": 54.92
  },
  "chosen": [
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.6",
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.3"
  ],
  "chosen_rationale": {
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.6": "best in-sample WER on the three fully covered dev clips",
    "specbleach:reduction_gain=0.1,suppression_strength=0.5,masking_depth=0.3": "runner-up: same operating point with less signal preservation, to test the depth axis on confirmation"
  },
  "finding": "Masking depth (signal preservation) is the dominant axis; NLM2D smoothing collapses WER (119.7% at 0 dB); aggressiveness has no effect at this operating point; whitening and heavier reduction both hurt.",
  "note": "In-sample only; locked confirmation speakers decide. Library: libspecbleach 0.4.1, CMake Release, pffft SIMD."
}
```
