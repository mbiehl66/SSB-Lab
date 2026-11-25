# Receiver noise classification — 2026-11-25

Baseline: 5a433ed258062fbaf7f8171b4eac5249193c670f. Inspected adaptive_rx.js, adaptive_rx_bridge.js, furnace_comb.js, solar_comb.js. Offline classifier-only transcription, not byte-identical browser replay. No runtime changes.

312 unique scenarios across four experiments: 140 initial (72 development, 68 evaluation), 48 robustness (40 static, 8 transitions), 68 impulsive follow-up, 56 broadband follow-up. Actual recordings F1/F2/F3/S1/S2; initial development F1/F2/S1, evaluation F3/S2; separate development/evaluation speakers. Short recordings looped. Reused sources in follow-ups, not independent installations. Synthetic flat/coloured noise, isolated carriers, 50/60/120 Hz harmonic combs, sustained harmonic vowel, clean speech, bandlimited impulses. Synthetic 60 Hz comb is a positive *pattern*, not proof of solar origin. Rates below are fraction of scored time active, not independent observations or clip-level recall.

## Held-out initial comparison, 68 scenarios

| Classifier | Positive time % | Negative time % |
|---|---:|---:|
| Furnace current |25.00|1.65|
| Furnace relaxed |93.25|8.90|
| Furnace residual guard |76.44|2.81|
| Solar current |73.75|0|
| Solar relaxed |95.75|0|
| Impulse current |5.67|3.89|
| Continuous full-band ratio 12 |73.17|0.71|
| Broadband lower-envelope flatness .90 |85.48|0.33|

Furnace candidate: existing gate OR relaxed gate (3 dB region prominence, 2 regions spanning 700 Hz, motion >=6 Hz, 16/25 scans, 80 scans confirmation), with additional >1 dB between-line prominence requirement if solar lock active. F3+Gaussian 0→100%; F3+S2 0→53.2%; F3+S2+impulses 0→52.5%. On stress: current 34.0% positive/0% negative, residual guard 71.1%/9.7%. Not suitable for auto notch activation.

Solar candidate: 15% line-energy fraction instead of 35%; remove dominant peak constraint, require four qualifying scans instead of two (not necessarily consecutive), retain track/parity/sector/effective line-count constraints. Real S2+Gaussian 59.5→100%, F3+S2 54.5→94.5%, F3+S2+impulses 28.5→80%. S1 never locks. Initial median acquisition .675→.750s. On stress current 44.4%/0, relaxed 46.9%/0; weak mixed-source robustness limited. Pure S2 release last-active 2.70–3.00s current, 3.10s candidate. Mixed 2.30–2.90s candidate.

## Impulsive follow-up, 68 scenarios

Each split 18 negatives, 8 weak and 8 strong simulated impulses. Continuous 0.5ms full-band and >1700Hz RMS, normalized to trailing 80ms median ending 6ms ago. Isolated burst <=4ms, prior/following 6ms quiet, 12ms refractory, require two events in 2s. Candidate ratios 5x full-band/7x high-band: dev weak93.2%, strong99.8%, negative2.2%; evaluation weak75.5%, strong99.2%, negative0%. Stricter 6x/9x: dev weak71.5%, strong93.2%, negative0%; eval weak39.5%, strong89.5%, negative0%. Current evaluation weak0%, strong39%, negative5.8%. Synthetic impulses only; real overload/ignition/switching transients not validated.

## Broadband follow-up, 56 scenarios

16s clips, 28 per split, white/pink-like/blue-like noise, mixed sources and controls. Current detector cold-start artefact persists until low startup samples age out of 10s window. Evaluation 5–8s current 0% positive/0% negative; 12–16s 83.3%/37.5%. Candidate: per-bin 25th percentile trailing up-to-10s history (>=40 scans), median in 24 bands, regress log band power on log centre frequency, residual RMS <2 dB, absolute slope <20 dB per natural log frequency, median-floor/mean-power fraction >.20. Evaluation early91.7%/0%, late100%/0%; dev identical. At 2.5dB residual threshold evaluation late false rate16.25%. Flag independently of other interference, not fallback.

## Decision

Shadow/diagnostic candidates only: relaxed solar, detrended broadband, dual-band impulse. Retain conservative furnace gate pending more discrimination and actual filter-benefit testing. Physical source, spectral pattern and suppression utility are distinct. Need independent recordings, real impulse captures, live timing, JS parity, CPU, and intelligibility/suppression tests before automatic activation. Results, scripts and frame histories archived in SSB_noise_classification_benchmark.zip in project conversation.