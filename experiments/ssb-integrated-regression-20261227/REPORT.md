# SSB Lab integrated regression — 2026-12-27

Application source at 7221a67bfd952c9baef8c4e8441a342114fd07a9 was tested on Linux. Commit 702798b919490b7c67465f5d8ec5ee35b5efc0bf adds two focused integration tests. Application source was unchanged.

| Check | Result |
|---|---|
| JavaScript app and repository tests, including new USB and comb checks | 46 passed |
| Python repository suite | 42 passed, 1 skipped |
| Mocked audio lifecycle tests | 14 passed |
| Generated AudioWorklets | All 5 current |
| DPDF runtime, both bundled models at 20/30/40 ms packets | Passed |
| VAD models and streaming | Passed |
| Chromium browser smoke test | Blocked, launcher has no executable |
| macOS CoreAudio and physical USB capture | Not tested |

The skipped upstream DPDF waveform/state equivalence test is CI-only. Real model runtime tests used the exact repository ONNX files, verified against Git blob hashes.

The new tests exercise preferred USB input, manual selection and fallback, and independent solar/furnace requests at full requested depth when enabled together. Existing tests cover RF gain and rejection of hardware squelch writes. The source-confirmation gates were removed, while spectral peak tracking remains active when the user enables a comb.

The software regression suite passed within the tested scope. Live macOS audio stability remains unresolved. No claim of a hardware fix is made.

## Reproduction

Run `python3 app/SSB_Speech_Lab_v4_2_0/build_worklets.py --check`, `node --test tests/*.cjs app/SSB_Speech_Lab_v4_2_0/tests/*.test.cjs`, and the Python unittest suites in `tests/` and `app/SSB_Speech_Lab_v4_2_0/tests/` with the app on PYTHONPATH. Use the app's Python dependencies and bundled models. The browser smoke test requires a working Chromium executable.
