> **Update 5 November 2026:** The DPDFNet-2/Faster-Whisper WER evaluation has now been executed, including a frozen 2.7 kHz development selection and independent-speaker validation across four SSB bandwidths. See [WER_FINAL_REPORT_20261105.md](WER_FINAL_REPORT_20261105.md) and the accompanying WER CSV files. The material below documents the preceding acoustic-only stage, not the latest conclusions.

# SSB Bandwidth Experiment — 2026-11-05

**Completed:** 4 SSB-bandwidth input generation (2.1/2.4/2.7/3.0 kHz), strict speech-free noise controls, 720 conventional-filter acoustic observations, 7 passing automated checks, offline A/B listening preview. **Not completed:** DPDFNet-2 and Faster-Whisper WER evaluation (Python 3.12 native dependencies unavailable in current Python 3.13 execution environment).

Read [`REPORT.md`](REPORT.md) before interpreting any results. It separates measured acoustic metrics from as-yet-unmeasured ASR conclusions.

Files:

- `dataset/manifest.json`, `dataset/audio/`: matched source inputs: 192 conditions × clean/noise/raw = 576 FLACs. Original LibriSpeech source chapters are not bundled; the dataset can be regenerated from the separately supplied `dev-clean.tar.gz`. The upstream corpus is CC BY 4.0.
- `build_bandwidth_dataset.py`: regenerate mixtures from dev-clean tar.gz or extracted chapters and verify target SNRs.
- `measure_cf.py`: reproduce objective conventional-filter metrics using `broadband_chain.py` from SSB Speech Lab v4.2.0.
- `cf_acoustic_all.csv`: 720 individual measured rows (not WER).
- `cf_acoustic_summary.csv`: per-bandwidth/SNR/profile mean metrics.
- `run_dpdf_asr.py`: offline Python 3.12 DPDF/Whisper runner with separate development/validation phases; does not run natively in this Python 3.13 environment.
- `freeze_wer.py`: lock WER-optimized per-SNR settings before speaker/bandwidth robustness checks.
- `test_benchmark.py`: seven unit, integrity and stage-level tests.
- `listening_preview/index.html`: an offline comparison for two check speakers across four bandwidths and -5/0/+5/+10 dB. All files local.

**Experiment design:** 2.7 kHz primary. Speaker-disjoint robustness checks at all four bandwidths. Blankers, notches and repeated receiver bandpasses off. No recorded radio speech contaminates the noise source. The validation speakers were already encountered in earlier project experiments; the data are speaker-disjoint relative to this run's two development speakers but not a completely new final holdout.

This experiment ZIP is a local project artifact. GitHub stores scripts, reports and measurements; binary audio datasets stay outside the repository under its existing `.gitignore` policy.