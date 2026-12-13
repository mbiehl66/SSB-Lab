# ONNX runtime footprint and native inference pilot — 2026-12-13

Research only; production runtime unchanged. The uploaded dpdfnet2_8khz(1).onnx was converted locally to an SSBW1 tensor archive and executed by an experimental NumPy/SciPy graph interpreter. This is an 8 kHz reference, not the production trained 16 kHz DPDFNet-2/-8 models. No WRR, complete audio pipeline, Mac, Chromebook, VAD or DeepCW benchmark is implied.

## Footprint
Linux x86_64 Python 3.13 environment, du -sh allocated disk usage: ONNX Runtime 1.31.1 68 MiB, CPU PyTorch 2.10.0 739 MiB (package directories, excluding metadata and transitive dependencies). Apparent file sizes 65.49 and 702.11 MiB respectively. Supplied CPython 3.12 ONNX Runtime wheel 23,760,988 bytes. Six current main model graphs total 41,490,285 bytes (approximately 39.57 MiB).

## Benchmark
AMD EPYC 9V74 cloud CPU, OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1, ORT_DISABLE_TELEMETRY=1, ORT CPUExecutionProvider with intra/inter-op threads=1. Seed 42, 220 sequential synthetic spectral frames (normal mean 0, SD 0.01, shape [1,1,81,2], float32), initially zero recurrent state shape [37860], each model feeds back its own state. Discard first 20 warm-up frames. Wall-clock model.run only, no audio FFT or resampling. Hop 10 ms.

| Method | Mean ms | Median ms | p95 ms |
|---|---:|---:|---:|
| ONNX Runtime | 1.040447375 | 0.986225500 | 1.322341550 |
| NumPy/SciPy interpreter | 12.430732135 | 11.935952000 | 14.780294200 |

Max absolute spectral difference 1.3969838619232178e-08; RMS difference 7.354442610463252e-10. This is a synthetic numerical smoke test, not an end-to-end validation. Prototype conversion and inference scripts remain local to the execution session. ONNX is about 12x faster in this comparison; generic NumPy interpreter does not meet real-time target. No production dependency should be removed until a functionally equivalent and real-time replacement has passed tests for all production models. Actual macOS footprint and performance remain unmeasured.
