# Confirmation at beam=2 (policy default)

8 samples per bucket (2 clips x 4 seeds), worst sample dropped,
7 pooled. Weighted WER counts insertions twice.

## Plain WER

| Condition | -10.0 | -7.5 | -5.0 | -2.5 | +0.0 | +2.5 | +5.0 |
|---|---|---|---|---|---|---|---|
| DPDFNet-8 | 97.2 | 86.8 | 74.6 | 61.6 | 53.2 | 36.3 | 27.0 |
| specbleach mask 0.3 | 107.1 | 93.9 | 87.8 | 77.6 | 58.3 | 46.1 | 33.4 |
| specbleach mask 0.6 | 103.4 | 95.3 | 84.5 | 78.1 | 59.4 | 48.3 | 33.5 |
| Raw | 105.1 | 94.6 | 90.1 | 83.3 | 63.7 | 49.2 | 35.6 |

## Insertion-weighted WER (I x2)

| Condition | -10.0 | -7.5 | -5.0 | -2.5 | +0.0 | +2.5 | +5.0 |
|---|---|---|---|---|---|---|---|
| DPDFNet-8 | 112.3 | 97.7 | 84.2 | 69.7 | 59.9 | 39.9 | 30.1 |
| specbleach mask 0.3 | 121.1 | 102.7 | 99.7 | 88.5 | 64.9 | 51.4 | 37.8 |
| specbleach mask 0.6 | 112.6 | 104.5 | 92.1 | 87.7 | 66.6 | 53.7 | 37.0 |
| Raw | 114.2 | 98.1 | 96.2 | 92.9 | 72.4 | 55.1 | 38.9 |

## Error breakdown (all SNRs pooled)

| Condition | S | D | I | samples |
|---|---|---|---|---|
| DPDFNet-8 | 4763 | 260 | 980 | 56 |
| specbleach mask 0.3 | 5478 | 337 | 1072 | 56 |
| specbleach mask 0.6 | 5559 | 378 | 809 | 56 |
| Raw | 5320 | 881 | 999 | 56 |
