# DPDF models with several frames per run

`source/` holds the exported listening models as they were until 2026-12-31. They
process one 10 ms frame per run. `build_multiframe.py` rebuilds them for 1 to 8
frames per run, with the same weights, delays and arithmetic:

    python build_multiframe.py source/dpdfnet8_ssb_step1000.onnx TARGET.onnx   # needs onnx

The rebuilt files keep their names in `ssb/suppression/neural/models/`.
Earlier experiments that refer to those paths used the files in `source/`.

Time for 40 ms of audio, one thread, 2.8 GHz Xeon:

| Model | ONNX Runtime | Source | Rebuilt |
|---|---|---|---|
| DPDF-8 | 1.32.0 | 31.8 ms | 11.9 ms |
| DPDF-8 | 1.16.3 (macOS 10.15) | 21.2 ms | 10.9 ms |
| DPDF-2 | 1.32.0 | 12.8 ms | 6.0 ms |
| DPDF-2 | 1.16.3 (macOS 10.15) | 8.7 ms | 6.1 ms |

The output differs from the source models by -109 dB or less (rounding).
`tests/test_dpdf_native.py` compares both.
