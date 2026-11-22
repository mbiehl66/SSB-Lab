# Actual streaming DPDFNet with DeepCW multi — 2026-11-22

**Status:** 72 successful decoder runs. No production changes. [GitHub Actions run](https://github.com/mbiehl66/SSB-Lab/actions/runs/45043033988); retrieve the downloadable artifact \`deepcw-actual-dpdfnet-stream\` to examine all 72 JSONL records, exact decoded A/B transcripts, station-opening events, output RMS, and result summary.

**Reproduction:** [cw_dpdf_stream.py](cw_dpdf_stream.py) and [GitHub Actions workflow](../../.github/workflows/cw-dpdf-net.yml).

## Model provenance

- **No processing:** direct 48 kHz audio to actual DeepCW multi neural CW decoder.
- **DPDFNet-8 SSB:** actual repository model \`app/SSB_Speech_Lab_v4_2_0/ssb/suppression/neural/models/dpdfnet8_ssb_step1000.onnx\`, SHA256 \`cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37\`. The app's default \`StreamBackend(engine="dpdfnet",packet_ms=20)\` automatically selects this model; 16 kHz native processing and app's continuous FIR rate conversion to/from 48 kHz.
- **DPDFNet-2 8 kHz:** user-supplied \`dpdfnet2_8khz(1).onnx\`, SHA256 \`6218f1dbd6e4bac5768c63b7d899fe7b84b3788f2a35c4e246d4ab0946165c5d\`; CI fetched the official [Ceva-IP DPDFNet ONNX repository](https://huggingface.co/Ceva-IP/DPDFNet/blob/main/onnx/dpdfnet2_8khz.onnx), **verified exact SHA256 byte identity to the upload**, and processed it with the app's \`StatefulDpdfStream("dpdfnet2_8khz",onnx_path=...)\` substituted inside the same 20 ms packet-forming StreamBackend. The 8 kHz checkpoint was never mislabelled or passed to a 16 kHz runtime.
- Python package \`dpdfnet==0.6.0\`; \`onnxruntime\` CPU; both modes use the **actual causal stream backend**, not an offline non-causal enhancement function. Model state is reset for each case. **Not tested:** browser's AudioWorklet timing and auto dry/wet alignment, Mac inference deadline, independent noise adaptation, or any mixture setting other than full wet.

## Design and outcome

Alternating **A/B/A/B CW operators**, reference messages \`CQ DE K1ABC\` / \`K1ABC DE K2XYZ\` and \`R R 599 K\` / \`RR 73\`, 23 WPM, 5 ms amplitude ramps, 700 Hz A carrier, B offset by 25/40/60/100 Hz. Conditions: band-limited Gaussian noise at audio whole-file SNR −8, 0 or +30 dB; two independent noise seeds (11 and 23), matched across three preprocessors. 4×3×2=**24 matched audio cases**, each decoded with three preprocessors, **72 full DeepCW runs**. Cleanish +30 dB is an approximate control, not mathematically noiseless.

Text is aggregated per nominal carrier and compared separately to each operator's truth using uppercase alphanumeric Levenshtein character edit distance, then weighted across 15-character A and 16-character B references. This estimates character error but is sensitive to the currently imperfect channel tracking. A one-off earlier three-case screen of seed 11 should **not** override this paired two-seed result.

### Overall means (each model n=24 matched cases)

| Profile | Mean CER | Difference from unprocessed |
|---|---:|---:|
| Unprocessed DeepCW input | **26.75%** | Reference |
| App default DPDFNet-8 SSB fine-tune | 28.09% | **+1.34 pp worse** |
| User DPDFNet-2 8 kHz | 51.34% | **+24.59 pp worse** |

Mean CER by station across 24 cases:

| Profile | Operator A | Operator B |
|---|---:|---:|
| Unprocessed | 25.56% | 27.86% |
| DPDFNet-8 SSB | 25.00% | 30.99% |
| DPDFNet-2 8 kHz | 42.78% | 59.38% |

### SNR-specific mean CER (n=8 audio cases per SNR/profile)

| Audio SNR | Unprocessed | DPDFNet-8 SSB | DPDFNet-2 8 kHz |
|---|---:|---:|---:|
| −8 dB | **28.63%** | 33.06% | 63.71% |
| 0 dB | **25.81%** | 30.65% | 32.26% |
| +30 dB | 25.81% | **20.56%** | 58.06% |

### All offset/SNR cells (mean of two seeds, %, lower is better)

| Separation | SNR | Raw | DPDF-8 SSB | DPDF-2 8k |
|---:|---:|---:|---:|---:|
| 25 Hz | −8 | **38.71** | 46.77 | 70.97 |
| 25 Hz | 0 | **33.87** | 35.48 | **33.87** |
| 25 Hz | +30 | **38.71** | **38.71** | 58.06 |
| 40 Hz | −8 | 43.55 | **40.32** | 74.19 |
| 40 Hz | 0 | 37.10 | **35.48** | 37.10 |
| 40 Hz | +30 | 45.16 | **33.87** | 62.90 |
| 60 Hz | −8 | **16.13** | 17.74 | 50.00 |
| 60 Hz | 0 | **16.13** | 25.81 | 25.81 |
| 60 Hz | +30 | 9.68 | **3.23** | 45.16 |
| 100 Hz | −8 | **16.13** | 27.42 | 59.68 |
| 100 Hz | 0 | **16.13** | 25.81 | 32.26 |
| 100 Hz | +30 | 9.68 | **6.45** | 66.13 |

## Interpretation and recommendation

1. **Do not activate DPDFNet globally ahead of CW decoder** based on this experiment. In the **two noisy levels** both trained speech-enhancement models increase mean character errors. DPDFNet-2 8 kHz is particularly unsuitable.
2. **DPDFNet-8 SSB** is not always destructive: it improved the 40 Hz separated pair at all three SNR values and improved some +30 dB conditions. This nonuniform effect suggests that strong conclusions about close-offset selection need independent seeds, real off-air text-grounded audio, and channel-tracker stability improvements.
3. No claim that DPDF cannot improve audio for human CW listening; the measured metric is **decoder CER**, not subjective listening quality or absolute noise reduction.
4. **No impulse blanker and no RNNoise** were evaluated, by design per user instruction. The DPDF experiment intentionally isolates the neural suppressor from the conventional front end.
5. The background model was synthetic band-limited Gaussian. This test does **not** establish behavior with specific recorded furnace/solar interference or weak overlapping CW in a live QSO.

**Production guidance:** keep the direct unprocessed digital audio tap to DeepCW multi by default, and leave DPDFNet an opt-in experimental option pending further validation. Do not merge or change defaults from this exploratory branch.
