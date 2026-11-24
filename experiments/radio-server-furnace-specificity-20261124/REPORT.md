# Phase 26 — furnace specificity investigation (experimental only)

2026-11-24. Base db51523950c995a5eaa6e92acac1709d7f9b2adf. User prioritizes distinct interference signatures. No runtime code, production settings or defaults changed. Do not install the candidate yet: improved specificity trades off furnace attenuation/recognition and fails acquisition on the second furnace recording.

## Baseline and candidate
Existing 4096-point, 8 ms furnace detector proposes narrow local maxima (4 dB height, 60 Hz measured maximum width, 800 Hz protected floor). It has no source-specific acquisition gate. Median proposed count 16 on each furnace recording, 16 on solar1, 19 on solar2, 14–15 on Gaussian and 10–14 on clean speech (12 speakers). The 19 is NOT a solar-detector notch count: phase25 fast60 full-chain serial solar2 replay had median 40 requested notches after lock, maximum and final 41. A 60 Hz lattice over 250–2950 Hz has about 45 lines. Do not impose a 19-notch cap. Keep the verified-line protection and current solar policy.

Experimental furnace_signature.js wraps unchanged FurnaceCombTracker. Causal .5 s averaged dB envelope, smoothed peaks at least 5 dB above local median, at least three regions spanning 900 Hz with successive-scan association within 35 Hz; 96 ms nearest-peak displacement heuristic >=6 Hz median on peaks of depth >=.7 within 75 Hz of those regions; at least 12 positive motion scans in 25, 40 consecutive good+motion scans; notch only candidate peaks within 75 Hz of persistent regions. This is not physical source identification; may miss true furnace noise and falsely identify unseen inputs. Separate file, not wired into the server. Synthetic test matched the final research prototype exactly on stationary/drifting spectra, rejected stationary and accepted drifting (337/400 scans); reset and unsupported FFT tests passed.

## Offline screen
Exact baseline furnace_comb.js ced9d11aee60d7498e095ca25dd18ff43c0491a6, interference_suppression.js c01313dd68612a822e02206cc6ef284ef7cf8134, tracker_spectrum.py fd6949cb760853c75d03fe846d273beba5af0f91. Noise and speech causally bandlimited 250–2950 Hz, normalized .08 RMS. Existing RxFrontEnd, notch .7, other filters disabled. Every 384 input samples, render then update spectrum/notches. No DPDF, VAD, RMS restoration, actual hardware or LAN. Earlier loose/strict/slow and selective versions recorded in raw archive. Final stricter confirmation was selected after observing early false activations; these are development controls, not an independent validation set. Earlier selective2 gate passed 20 distinct clean speakers and three Gaussian controls with exact bypass; final gate is identical except longer confirmation (40 scans), which can only remove eligible requests, so those zero-request controls remain zero by construction, not a fresh rerun. Final gate directly replayed both furnaces, both solars, stationary tone/comb and three vowel proxies.

| Signal | Baseline attenuation dB | Final selective dB |
|---|---:|---:|
| Furnace 1 | 2.079 | 1.584 |
| Furnace 2 | 1.002 | 0 |
| Solar 1 | .712 | 0 |
| Solar 2 | 2.674 | 0 |
| 1500 Hz tone | 10.056 | 0 |
| vowel 100 Hz | 11.313 | 0 |
| vowel 180 Hz | 10.437 | 0 |
| vowel 220 Hz | 10.315 | 0 |

Final gate furnace1 first notch 1.016 s vs baseline .024; 2142/2269 scans active. All other final screen inputs exact bypass. Furnace2 contains less distinct persistent bands and speech-like structure; cannot establish that it is clean interference, excluded from recognition mixtures. This is a limitation, not grounds for assuming it is not furnace noise. Need more representative source recordings at different operating states/receiver tuning and levels. Retain user-selectable source-specific approach.

## Isolated filter speech screen
3 distinct test-clean speakers (2830-3979-0000,2961-960-0012,3570-5694-0001), 54 reference words per SNR, 5 SNRs, 45 actual ASR transcriptions, off/baseline/final selective. Furnace1 continuous noise history, common measured sustained >=1dB over 3x100ms plus .5s, cutoff 1.9 s, gain iterated to matched SNR, state retained across speech onset. Actual ASR model SHA256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef, int8 CPU beam1 no VAD/context. No neural suppression; isolated notch bank evaluation only. Pooled word counts within SNR and approved weights 5/32.5/32.5/20/10. Weighted WRR off/baseline/selective 75.4167/78.9815/76.5278; WER 30.5556/24.6759/27.6389; deletion rate 3.3796/1.8519/1.6667. Selective +1.1111 pp vs off, -2.4537 pp vs baseline. Three speakers, one noise recording, not evidence of general equivalence or superiority. No listening tests. Preserve current furnace filter as explicitly enabled option, investigate whether alternative signature retains more attenuation and better WRR without damaging speech before promotion.

Raw per-scan observations, failed/intermediate candidates, source-hash-verified dependencies, screen.py, heldout.py, wrr.py, test_signature.js, raw ASR counts/transcripts and summaries exported in phase26_furnace_validation.zip. To reproduce use the archive's flat source layout, decode the four original mp4 files to mono 48k f32le with ffmpeg, extract test-clean and ASR model into indicated directories. Run screen.py, heldout.py, wrr.py, node test_signature.js; historical intermediate candidates are preserved separately. No full server or live validation, no production change. Next validate with longer, representative furnace-only recordings and mixed speech/noise, and a full-chain WRR/listening screen before integrating.
