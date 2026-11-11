# Conventional three-filter chain: order and strength sweep

Development clips (5 clips, 1 seed), beam=2, 5 samples per bucket,
worst sample dropped. SNRs -10, -5, 0 dB.

| condition | -10 dB | -5 dB | +0 dB | mean |
|---|---|---|---|---|
| mask>multi>spectral,spectral=0.5,mask=0.25,multi=0.1 | 105.9 | 74.9 | 46.3 | 75.7 |
| mask>spectral>multi,spectral=0.5,mask=0.25,multi=0.1 | 94.6 | 71.4 | 40.9 | 69.0 |
| multi>mask>spectral,spectral=0.5,mask=0.25,multi=0.1 | 106.7 | 78.2 | 46.2 | 77.0 |
| multi>spectral>mask,spectral=0.5,mask=0.25,multi=0.1 | 106.0 | 76.4 | 43.7 | 75.4 |
| spectral>mask>multi,spectral=0.5,mask=0.25,multi=0.1 | 108.9 | 73.4 | 44.9 | 75.7 |
| spectral>multi>mask,spectral=0.35,mask=0.25,multi=0.1 | 137.4 | 77.2 | 44.0 | 86.2 |
| spectral>multi>mask,spectral=0.5,mask=0.15,multi=0.1 | 102.4 | 72.7 | 42.9 | 72.7 |
| spectral>multi>mask,spectral=0.5,mask=0.25,multi=0.05 | 101.8 | 86.5 | 44.9 | 77.7 |
| spectral>multi>mask,spectral=0.5,mask=0.25,multi=0.1 | 91.3 | 73.0 | 42.1 | 68.8 |
| spectral>multi>mask,spectral=0.5,mask=0.25,multi=0.2 | 98.3 | 76.4 | 43.8 | 72.9 |
| spectral>multi>mask,spectral=0.5,mask=0.35,multi=0.1 | 116.0 | 72.3 | 49.9 | 79.4 |
| spectral>multi>mask,spectral=0.65,mask=0.25,multi=0.1 | 92.3 | 73.7 | 50.2 | 72.1 |
| dpdfnet8 | 100.4 | 58.8 | 30.6 | 63.3 |
| unprocessed | 95.3 | 89.5 | 49.7 | 78.2 |

## Error composition (S / D / I per 100 words)

| condition | SNR | S | D | I | samples |
|---|---|---|---|---|---|
| mask|multi|spectral,s_spectral=0.5,s_mask=0.25,s_mul | -10 | 81.2 | 13.9 | 10.8 | 5 |
| mask|multi|spectral,s_spectral=0.5,s_mask=0.25,s_mul | -5 | 50.5 | 19.2 | 5.2 | 5 |
| mask|multi|spectral,s_spectral=0.5,s_mask=0.25,s_mul | +0 | 37.4 | 1.4 | 7.5 | 5 |
| mask|spectral|multi,s_spectral=0.5,s_mask=0.25,s_mul | -10 | 85.8 | 8.1 | 0.7 | 5 |
| mask|spectral|multi,s_spectral=0.5,s_mask=0.25,s_mul | -5 | 58.3 | 6.0 | 7.1 | 5 |
| mask|spectral|multi,s_spectral=0.5,s_mask=0.25,s_mul | +0 | 33.2 | 2.0 | 5.7 | 5 |
| multi|mask|spectral,s_spectral=0.5,s_mask=0.25,s_mul | -10 | 79.7 | 10.5 | 16.5 | 5 |
| multi|mask|spectral,s_spectral=0.5,s_mask=0.25,s_mul | -5 | 52.7 | 15.5 | 10.0 | 5 |
| multi|mask|spectral,s_spectral=0.5,s_mask=0.25,s_mul | +0 | 36.7 | 2.5 | 7.0 | 5 |
| multi|spectral|mask,s_spectral=0.5,s_mask=0.25,s_mul | -10 | 83.7 | 6.6 | 15.8 | 5 |
| multi|spectral|mask,s_spectral=0.5,s_mask=0.25,s_mul | -5 | 63.8 | 3.4 | 9.2 | 5 |
| multi|spectral|mask,s_spectral=0.5,s_mask=0.25,s_mul | +0 | 36.3 | 2.8 | 4.6 | 5 |
| spectral|mask|multi,s_spectral=0.5,s_mask=0.25,s_mul | -10 | 91.5 | 1.9 | 15.4 | 5 |
| spectral|mask|multi,s_spectral=0.5,s_mask=0.25,s_mul | -5 | 52.5 | 17.1 | 3.8 | 5 |
| spectral|mask|multi,s_spectral=0.5,s_mask=0.25,s_mul | +0 | 31.2 | 10.2 | 3.5 | 5 |
| spectral|multi|mask,s_spectral=0.35,s_mask=0.25,s_mu | -10 | 88.2 | 4.5 | 44.7 | 5 |
| spectral|multi|mask,s_spectral=0.35,s_mask=0.25,s_mu | -5 | 54.0 | 18.1 | 5.1 | 5 |
| spectral|multi|mask,s_spectral=0.35,s_mask=0.25,s_mu | +0 | 36.1 | 2.3 | 5.6 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.15,s_mul | -10 | 75.2 | 16.2 | 11.1 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.15,s_mul | -5 | 52.1 | 15.5 | 5.1 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.15,s_mul | +0 | 34.7 | 3.1 | 5.1 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.25,s_mul | -10 | 88.4 | 3.6 | 9.7 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.25,s_mul | -5 | 67.5 | 2.0 | 17.0 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.25,s_mul | +0 | 35.8 | 2.8 | 6.3 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.25,s_mul | -10 | 63.9 | 27.2 | 0.1 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.25,s_mul | -5 | 59.1 | 7.0 | 7.0 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.25,s_mul | +0 | 34.9 | 2.5 | 4.8 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.25,s_mul | -10 | 91.0 | 1.3 | 6.0 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.25,s_mul | -5 | 61.8 | 6.0 | 8.6 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.25,s_mul | +0 | 35.6 | 2.2 | 6.0 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.35,s_mul | -10 | 86.2 | 3.9 | 25.8 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.35,s_mul | -5 | 60.4 | 2.5 | 9.4 | 5 |
| spectral|multi|mask,s_spectral=0.5,s_mask=0.35,s_mul | +0 | 39.4 | 2.0 | 8.5 | 5 |
| spectral|multi|mask,s_spectral=0.65,s_mask=0.25,s_mu | -10 | 74.5 | 17.6 | 0.3 | 5 |
| spectral|multi|mask,s_spectral=0.65,s_mask=0.25,s_mu | -5 | 62.3 | 3.9 | 7.5 | 5 |
| spectral|multi|mask,s_spectral=0.65,s_mask=0.25,s_mu | +0 | 40.3 | 2.6 | 7.3 | 5 |
| dpdfnet8 | -10 | 72.7 | 8.9 | 18.9 | 5 |
| dpdfnet8 | -5 | 49.6 | 3.2 | 6.0 | 5 |
| dpdfnet8 | +0 | 24.7 | 1.9 | 4.0 | 5 |
| unprocessed | -10 | 88.7 | 6.3 | 0.3 | 5 |
| unprocessed | -5 | 65.0 | 20.5 | 4.0 | 5 |
| unprocessed | +0 | 39.5 | 2.2 | 8.0 | 5 |


## Confirmation speakers (6 samples, worst dropped -> 5 kept)

| condition | -10 dB | -5 dB | +0 dB |
|---|---|---|---|
| multi>mask>spectral,spectral=0.5,mask=0.25,multi=0.1 | 118.6 (5/6) | 85.5 (5/6) | 55.4 (5/6) |
| spectral>mask>multi,spectral=0.5,mask=0.25,multi=0.1 | 118.3 (5/6) | 94.9 (5/6) | 56.9 (5/6) |
| spectral>multi>mask,spectral=0.5,mask=0.15,multi=0.1 | 105.8 (5/6) | 93.8 (5/6) | 57.0 (5/6) |
| spectral>multi>mask,spectral=0.5,mask=0.25,multi=0.1 | 100.6 (5/6) | 92.4 (5/6) | 53.8 (5/6) |
