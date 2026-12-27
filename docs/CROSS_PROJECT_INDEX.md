# Cross-project research and data index

## SSB Lab integrated regression — 2026-12-27

[Report](https://github.com/mbiehl66/SSB-Lab/blob/f84576674eb45681d62b192ecbb9cba2dbcb1e96/experiments/ssb-integrated-regression-20261227/REPORT.md) records 46 JavaScript passes, 42 Python passes with one CI-only skip, 14 mocked audio lifecycle passes and five current worklets. Both bundled DPDF models and VAD streaming passed. Chromium and live macOS audio remain unverified. Focused USB selection and comb routing tests were added to main.


## SSB Lab furnace retirement — 2026-12-27

[Report and reproduction](https://github.com/mbiehl66/SSB-Lab/blob/d7f51502b2784aee92b317ec4cff4977d668a9e7/experiments/ssb-furnace-retirement-20261227/README.md) · [weighted WRR and WER](https://github.com/mbiehl66/SSB-Lab/blob/d7f51502b2784aee92b317ec4cff4977d668a9e7/experiments/ssb-furnace-retirement-20261227/summary.csv). Faster retirement, softer depth and the earlier gated tracker showed no consistent improvement across furnace and mixed noise. Production unchanged.


## SSB Lab final app validation and solar depth decay — 2026-12-27

[Final app replay](https://github.com/mbiehl66/SSB-Lab/blob/095bffa4ee6ebd0a9f4138434d7a2d1ee177df07/experiments/ssb-final-app-validation-20261227/README.md) · [weighted results](https://github.com/mbiehl66/SSB-Lab/blob/095bffa4ee6ebd0a9f4138434d7a2d1ee177df07/experiments/ssb-final-app-validation-20261227/results/summary.csv). Eight speakers, six SNRs, four noise conditions, offline app replay. No production change.

[Solar depth decay experiment](https://github.com/mbiehl66/SSB-Lab/blob/b3408a71cb8090172e4c5a2881c398d7ebfa467d/experiments/ssb-solar-fade-depth-20261227/README.md) · [paired intervals](https://github.com/mbiehl66/SSB-Lab/blob/b3408a71cb8090172e4c5a2881c398d7ebfa467d/experiments/ssb-solar-fade-depth-20261227/paired.csv). A 300 ms decay after missed scans showed no established WRR benefit and reduced mixed solar-only WRR. Candidate remains experimental.


Updated 2026-12-23. Private repository: `mbiehl66/SSB-Lab`. Shared discovery entry point for IF Audio Processing / SSB Lab and IC-7300 NR Replacement. GitHub remains the authoritative record. Do not merge experimental branches into production simply to share results.

## SSB Lab manual combs and speech preservation — 2026-12-25

[Report and reproduction](https://github.com/mbiehl66/SSB-Lab/blob/f493b1dff2d39003670cf1478aac2a2f9edafd40/experiments/ssb-manual-comb-speech-20261225/README.md) · [weighted WRR](https://github.com/mbiehl66/SSB-Lab/blob/f493b1dff2d39003670cf1478aac2a2f9edafd40/experiments/ssb-manual-comb-speech-20261225/results/final2/summary.csv) · [paired intervals](https://github.com/mbiehl66/SSB-Lab/blob/f493b1dff2d39003670cf1478aac2a2f9edafd40/experiments/ssb-manual-comb-speech-20261225/results/final2/paired.json) · [app change](https://github.com/mbiehl66/SSB-Lab/commit/65c8e278f71a49ce83d98c0ba0724ee9484cf869). Automatic source gates were removed. No tested change to combined notch depths or widths was validated for deployment.

## SSB Lab distinct noise gates — 2026-12-25

[Report and reproduction](https://github.com/mbiehl66/SSB-Lab/blob/b6b84e3c16843deea0109953ae951db95284baa7/experiments/ssb-distinct-noise-gates-20261225/README.md) · [weighted WRR](https://github.com/mbiehl66/SSB-Lab/blob/b6b84e3c16843deea0109953ae951db95284baa7/experiments/ssb-distinct-noise-gates-20261225/results/summary.csv) · [paired intervals](https://github.com/mbiehl66/SSB-Lab/blob/b6b84e3c16843deea0109953ae951db95284baa7/experiments/ssb-distinct-noise-gates-20261225/results/paired.csv) · [app implementation](https://github.com/mbiehl66/SSB-Lab/commit/6ee5296f9e5a91e71b21244df29062259c67108e). Eight-speaker validation found no established WRR improvement. The gates require a distributed solar comb or the supplied furnace signature before applying notches. Other sources may be missed or misidentified.

## SSB Lab solar and furnace interaction — 2026-12-25

[Report and reproduction](https://github.com/mbiehl66/SSB-Lab/blob/de53de88fb5dee485f19ab74fbd2688bd7401d24/experiments/ssb-solar-furnace-interaction-20261225/README.md) · [solar ablations](https://github.com/mbiehl66/SSB-Lab/blob/de53de88fb5dee485f19ab74fbd2688bd7401d24/experiments/ssb-solar-furnace-interaction-20261225/probe-results/summary.csv) · [frozen-control measurements](https://github.com/mbiehl66/SSB-Lab/blob/de53de88fb5dee485f19ab74fbd2688bd7401d24/experiments/ssb-solar-furnace-interaction-20261225/stage-results/paired.csv) · [cross-condition results](https://github.com/mbiehl66/SSB-Lab/blob/de53de88fb5dee485f19ab74fbd2688bd7401d24/experiments/ssb-solar-furnace-interaction-20261225/confirm-results/summary.csv). Twenty speakers at −5 and 0 dB. Raw solar detector input improved solar-only WRR by 3.79 pp but reduced mixed WRR by 1.70 pp. Frozen furnace muting improved solar-only WRR by 4.83 pp. No production changes. The [recording check](https://github.com/mbiehl66/SSB-Lab/blob/de53de88fb5dee485f19ab74fbd2688bd7401d24/experiments/ssb-solar-furnace-interaction-20261225/recording-check/README.md) found a solar-like 60 Hz comb in the supplied live recording, with furnace unconfirmed.

## SSB Lab expanded residual validation — 2026-12-24

[Report and reproduction](https://github.com/mbiehl66/SSB-Lab/blob/514650e52bedcbc7434b6f389255f067bee2afd2/experiments/ssb-residual-expanded-20261224/README.md) · [weighted WRR](https://github.com/mbiehl66/SSB-Lab/blob/514650e52bedcbc7434b6f389255f067bee2afd2/experiments/ssb-residual-expanded-20261224/results/summary.csv) · [per-SNR scores](https://github.com/mbiehl66/SSB-Lab/blob/514650e52bedcbc7434b6f389255f067bee2afd2/experiments/ssb-residual-expanded-20261224/results/anchors.csv) · [paired intervals](https://github.com/mbiehl66/SSB-Lab/blob/514650e52bedcbc7434b6f389255f067bee2afd2/experiments/ssb-residual-expanded-20261224/results/paired.csv). Twenty speakers, six SNRs, four conditions and 1,440 scored outputs. Sequential minus parallel weighted WRR was −0.59 pp furnace, −2.87 pp solar, −0.20 pp mixed and +1.49 pp synthetic Gaussian. The solar interval excluded zero. Retain production unchanged pending investigation. Gaussian is a proxy for ordinary noise.

## IC-7300 combined 8 kHz replay — 2026-12-24

[Report and reproduction](https://github.com/mbiehl66/SSB-Lab/blob/f1572cff3b72153fd0b7fc0576e44b546f1cad8d/experiments/ic7300_combined_8k_20261224/README.md) · [weighted results](https://github.com/mbiehl66/SSB-Lab/blob/f1572cff3b72153fd0b7fc0576e44b546f1cad8d/experiments/ic7300_combined_8k_20261224/results_v3/summary.csv) · [per-SNR results](https://github.com/mbiehl66/SSB-Lab/blob/f1572cff3b72153fd0b7fc0576e44b546f1cad8d/experiments/ic7300_combined_8k_20261224/results_v3/anchors.csv) · [paired contrasts](https://github.com/mbiehl66/SSB-Lab/blob/f1572cff3b72153fd0b7fc0576e44b546f1cad8d/experiments/ic7300_combined_8k_20261224/results_v3/contrasts.csv) · [raw counts](https://github.com/mbiehl66/SSB-Lab/blob/f1572cff3b72153fd0b7fc0576e44b546f1cad8d/experiments/ic7300_combined_8k_20261224/results_v3/counts.csv). Branch `experiment/ic7300-combined-8k-20261224`, commit `f1572cff3b72153fd0b7fc0576e44b546f1cad8d`. Eight speakers, five SNRs, three noise conditions, 1,200 scored outputs. Mixed full serial chain 50.19% weighted WRR versus NR alone 52.08% and solar → NR 53.04%. No promotion to firmware. Source archive checksums and limits are in the report.

## IC-7300 shared comb comparison — 2026-12-24

[Report and reproduction](https://github.com/mbiehl66/SSB-Lab/blob/2f29ace9b2ee990728127381cc617affdd26e58a/experiments/ic7300_shared_comb_20261224/README.md) · [weighted scores](https://github.com/mbiehl66/SSB-Lab/blob/2f29ace9b2ee990728127381cc617affdd26e58a/experiments/ic7300_shared_comb_20261224/results/summary.csv) · [per-SNR scores](https://github.com/mbiehl66/SSB-Lab/blob/2f29ace9b2ee990728127381cc617affdd26e58a/experiments/ic7300_shared_comb_20261224/results/anchors.csv) · [paired counts](https://github.com/mbiehl66/SSB-Lab/blob/2f29ace9b2ee990728127381cc617affdd26e58a/experiments/ic7300_shared_comb_20261224/results/counts.csv) · [bootstrap intervals](https://github.com/mbiehl66/SSB-Lab/blob/2f29ace9b2ee990728127381cc617affdd26e58a/experiments/ic7300_shared_comb_20261224/results/paired.json). Branch `experiment/ic7300-shared-comb-20261224`, commit `2f29ace9b2ee990728127381cc617affdd26e58a`. Eight speakers, five SNR anchors, three noise conditions. Shared minus separate weighted WRR was −1.44 points for furnace, +1.03 for solar and +0.69 for mixed noise. Retain separate paths. The source audio and model remain in the private Library, with archive SHA-256 values in the report. No software changes.

## IC-7300 common filter audit — 2026-12-24

[Audit and limitations](IC7300_COMMON_FILTER_AUDIT_20261224.md) · [calibration regression](../app/SSB_Speech_Lab_v4_2_0/tests/ic7300_mvdr_calibration.test.cjs) · [radio candidate reference](https://github.com/mbiehl66/SSB-Lab/commit/1511f2714fa371e8c4ceddabaf5dadc12956242c). The app hybrid table now matches the revised radio exponent anchors. The app and radio use different analysis geometry and blend schedules. No new WRR measurement or radio installation is claimed.

## Retrieval instructions for ChatGPT projects

- Use the connected GitHub account, fetch by exact repository path and branch/ref below. Code search is not currently indexed and normally covers only the default branch. Missing search hits do not imply missing data.
- Read the report, actual per-SNR and weighted WRR tables, paired counts, protocol, and provenance. Use experiment-specific weights and definitions; do not silently substitute 1-WER or combine incomparable evaluations.
- For large archives use authenticated GitHub download when committed, or the personal ChatGPT Library paths below. Attach/import Library files into the receiving project if necessary; verify SHA-256 against source records. GitHub text access does not establish binary runtime access.
- Record repository, ref, commit SHA and exact path when citing results. All links require existing authorization.

## SSB Lab radio RF gain — 2026-12-24

[Application changelog](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/CHANGELOG.md) and [CI-V tests](https://github.com/mbiehl66/SSB-Lab/blob/main/tests/test_civ_meters.py) document the standalone RF gain slider. Hardware squelch is left unchanged by the app. Live-radio verification remains outstanding.

## SSB Lab radio RF gain — 2026-12-24

[Application changelog](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/CHANGELOG.md) and [CI-V regression tests](https://github.com/mbiehl66/SSB-Lab/blob/main/tests/test_civ_meters.py) document separate RF gain (14 02) and squelch (14 03) controls. Hardware behavior remains unverified.

## SSB Lab receive spectrum — 2026-12-23

[Application changelog](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/CHANGELOG.md), [UI source](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/ssb/interface/interface.html), [routing regression](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/tests/spectrum_taps.test.cjs). The input spectrum now taps raw demodulated AF before all filtering; output remains pre-gain filtered AF. The post-front-end meter reference and filter processing are unchanged. Regression tested locally (two tests); live-radio and release validation separate.

See additionally pinned commit `32cdf8a6fb57c7bc547daa64297caa4af15f16a3`: [acoustic validation](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectrum-tap-validation-20261223/experiments/spectrum-tap-validation-20261223) and its [results.json](https://github.com/mbiehl66/SSB-Lab/blob/32cdf8a6fb57c7bc547daa64297caa4af15f16a3/experiments/spectrum-tap-validation-20261223/results.json). Solar 2a repeated noise-only analysis with exact trained 16 kHz weights: median input tooth prominence 15.25 dB, solar only -2.84 dB, DPDF-2 only 12.31 dB, DPDF-8 only 14.40 dB. No WRR claim; this isolates spectral display behavior.

The previously indexed solar attenuation and solar–furnace interaction reports expressly record no production promotion: the source modules in main are not the newer experimental algorithms. Preserve experimental results, do not describe research indexing as deployment.

## Receiver noise recordings — 2026-12-23

[Data branch](https://github.com/mbiehl66/SSB-Lab/tree/data/receiver-noise-20261223), pinned commit `c1eae0b3847ff5f03062ba63008234ab4067d641`. [Usage and limitations](https://github.com/mbiehl66/SSB-Lab/blob/c1eae0b3847ff5f03062ba63008234ab4067d641/datasets/receiver-noise-20261223/README.md), [clip manifest](https://github.com/mbiehl66/SSB-Lab/blob/c1eae0b3847ff5f03062ba63008234ab4067d641/datasets/receiver-noise-20261223/manifest.csv), [detailed measurements](https://github.com/mbiehl66/SSB-Lab/blob/c1eae0b3847ff5f03062ba63008234ab4067d641/datasets/receiver-noise-20261223/manifest.json), [mixing script](https://github.com/mbiehl66/SSB-Lab/blob/c1eae0b3847ff5f03062ba63008234ab4067d641/datasets/receiver-noise-20261223/mix_noise.py).

- [Furnace-labelled](https://github.com/mbiehl66/SSB-Lab/blob/c1eae0b3847ff5f03062ba63008234ab4067d641/datasets/receiver-noise-20261223/af_furnace.zip) — 103.744 s, 11 excerpts. SHA-256 `d3f62dafd674c2b1b4e498354688b6a56773e7d4cd8ec87f09db7ffd81704db0`.
- [Unspecified AF noise](https://github.com/mbiehl66/SSB-Lab/blob/c1eae0b3847ff5f03062ba63008234ab4067d641/datasets/receiver-noise-20261223/af_noise.zip) — 27.520 s, 6 excerpts. SHA-256 `965b9979e0a72a82cd6a3c32b19d6ffb9e7182f95da8ec172d80654f7a67b0ca`.
- [40 m solar/furnace/voice-labelled mix](https://github.com/mbiehl66/SSB-Lab/blob/c1eae0b3847ff5f03062ba63008234ab4067d641/datasets/receiver-noise-20261223/af_40m_mixed.zip) — 62.699 s, 7 excerpts. SHA-256 `6156f54fa9cf7a36af74f84b1ed8cce2202ad8d96b4257a0856b1e334cae78b3`.

Original PCM and non-overlapping excerpts are included. Labels are provisional, and speech-free status is unverified. Use the mixed recording for real-mixture listening or stress tests. For controlled WRR, select verified noise-only material and independent clean speech. The mixer uses whole-interval RMS SNR and a shared peak scale. All excerpts from a source are correlated; keep them together across splits. GitHub hashes and archive integrity were checked locally and against the remote tree. No filter performance or software change was evaluated.

## Shared data

| Dataset | Location | Scope and limitations |
|---|---|---|
| Solar comb | [README](https://github.com/mbiehl66/SSB-Lab/blob/data/solar-samples-20261221/datasets/solar-samples-20261221/README.md), [source ZIP](https://github.com/mbiehl66/SSB-Lab/blob/data/solar-samples-20261221/datasets/solar-samples-20261221/Solar_samples_sources.zip), [verified hashes](https://github.com/mbiehl66/SSB-Lab/blob/data/solar-samples-20261221/datasets/solar-samples-20261221/verified.csv); Library `/IF Audio Processing/Solar_samples_sources.zip` | 40 hash-verified mixtures: 10 development, 30 evaluation; shared interference recordings across splits. |
| HF-EVAL v1 | [Artifact record](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/hf-eval-v1-20261220/ARTIFACTS.md), [recovery and archive hashes](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/hf-eval-v1-20261220/ARCHIVE_RECOVERY.md) | 3,200 cases, 896 components, 800 primary cases. Audio not pushed due to unverified redistribution permissions. Six archives confirmed listed in the personal Library. |
| Furnace | [Dec 22 optimization](https://github.com/mbiehl66/SSB-Lab/tree/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222); Library `/IF Audio Processing/furnace_optimization_20261222.zip`, `/IF Audio Processing/furnace_modulation_20261221.zip` | Reports and CSVs in experiment branch; Library archives listed, not newly hash-verified here. |

### HF-EVAL v1 Library folder

`/HF Audio Evaluation Shared/` (not a GitHub directory):
- `HF_Eval_v1_Components_Development.zip`
- `HF_Eval_v1_Components_Supplementary.zip`
- `HF_Eval_v1_Components_Primary.zip`
- `HF_Eval_v1_Original_Recordings.zip`
- `HF_Eval_v1_Ready_Test.zip`
- `HF_Eval_v1_metadata.bundle`

Receiving-project permission and runtime access must be verified there. Archives were listed from the originating project on 2026-12-22. No permissions or data redistribution changed.

## Recent research file inventory

Paths below were discovered via branch comparisons with main, not a complete recursive inventory. Some files are inherited from earlier experiment branches. Pin the actual source commit when using results.

### [data/solar-samples-20261221](https://github.com/mbiehl66/SSB-Lab/tree/data/solar-samples-20261221)
- [`datasets/solar-samples-20261221/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/data/solar-samples-20261221/datasets/solar-samples-20261221/README.md)
- [`datasets/solar-samples-20261221/Solar_samples_sources.zip`](https://github.com/mbiehl66/SSB-Lab/blob/data/solar-samples-20261221/datasets/solar-samples-20261221/Solar_samples_sources.zip)
- [`datasets/solar-samples-20261221/verified.csv`](https://github.com/mbiehl66/SSB-Lab/blob/data/solar-samples-20261221/datasets/solar-samples-20261221/verified.csv)

### [experiment/furnace-modulation-20261221](https://github.com/mbiehl66/SSB-Lab/tree/experiment/furnace-modulation-20261221)
- [`experiments/furnace-modulation-20261221/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-modulation-20261221/README.md)
- [`experiments/furnace-modulation-20261221/validation_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-modulation-20261221/validation_per_snr.csv)
- [`experiments/furnace-optimization-20261222/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/README.md)
- [`experiments/furnace-optimization-20261222/characterize.py`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/characterize.py)
- [`experiments/furnace-optimization-20261222/dev.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/dev.csv)
- [`experiments/furnace-optimization-20261222/dev_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/dev_summary.csv)
- [`experiments/furnace-optimization-20261222/optimize.py`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/optimize.py)
- [`experiments/furnace-optimization-20261222/recover_subset.py`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/recover_subset.py)
- [`experiments/furnace-optimization-20261222/screen.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/screen.csv)
- [`experiments/furnace-optimization-20261222/screen_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/screen_summary.csv)
- [`experiments/furnace-optimization-20261222/validation.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/validation.csv)
- [`experiments/furnace-optimization-20261222/validation_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/furnace-modulation-20261221/experiments/furnace-optimization-20261222/validation_summary.csv)

### [experiment/solar-attenuation-optimization-20261221](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-attenuation-optimization-20261221)
- [`experiments/app-adaptation-taper-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-adaptation-taper-20261220/README.md)
- [`experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md)
- [`experiments/app-adaptation-taper-20261220/taper_bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-adaptation-taper-20261220/taper_bootstrap.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-adaptation-taper-20261220/taper_by_snr.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv)
- [`experiments/app-adaptation-taper-20261220/taper_screen.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-adaptation-taper-20261220/taper_screen.csv)
- [`experiments/app-adaptation-taper-20261220/taper_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-adaptation-taper-20261220/taper_weighted.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-adaptation-factorial-20261219/README.md)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv)
- [`experiments/app-fft-large-validation-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-large-validation-20261219/README.md)
- [`experiments/app-fft-large-validation-20261219/bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-large-validation-20261219/bootstrap.csv)
- [`experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-large-validation-20261219/counts.csv)
- [`experiments/app-fft-large-validation-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-large-validation-20261219/per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-fft-large-validation-20261219/weighted.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-mvdr-smooth-dial-20261219/README.md)
- [`experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv)
- [`experiments/app-mvdr-wrr-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-mvdr-wrr-20261219/README.md)
- [`experiments/app-mvdr-wrr-20261219/paired_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-mvdr-wrr-20261219/paired_counts.csv)
- [`experiments/app-mvdr-wrr-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-mvdr-wrr-20261219/per_snr.csv)
- [`experiments/app-mvdr-wrr-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/app-mvdr-wrr-20261219/weighted.csv)
- [`experiments/hf-eval-v1-20261220/ARTIFACTS.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/hf-eval-v1-20261220/ARTIFACTS.md)
- [`experiments/hf-eval-v1-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/hf-eval-v1-20261220/README.md)
- [`experiments/hf-eval-v1-benchmark-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/hf-eval-v1-benchmark-20261220/REPORT.md)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/hf-eval-v1-benchmark-20261220/neural_counts.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/hf-eval-v1-benchmark-20261220/neural_per_snr.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/hf-eval-v1-benchmark-20261220/neural_weighted.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/hf-eval-v1-benchmark-20261220/per_snr.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/hf-eval-v1-benchmark-20261220/weighted.csv)
- [`experiments/solar-attenuation-optimization-20261221/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/README.md)
- [`experiments/solar-attenuation-optimization-20261221/anchors.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/anchors.csv)
- [`experiments/solar-attenuation-optimization-20261221/listening-followup.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/listening-followup.md)
- [`experiments/solar-attenuation-optimization-20261221/offset-sensitivity/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/offset-sensitivity/REPORT.md)
- [`experiments/solar-attenuation-optimization-20261221/offset-sensitivity/acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/offset-sensitivity/acoustic.csv)
- [`experiments/solar-attenuation-optimization-20261221/offset-sensitivity/recognition.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/offset-sensitivity/recognition.csv)
- [`experiments/solar-attenuation-optimization-20261221/pitch-overlap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/pitch-overlap.csv)
- [`experiments/solar-attenuation-optimization-20261221/pitch-overlap.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/pitch-overlap.md)
- [`experiments/solar-attenuation-optimization-20261221/plus5-diagnostic.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/plus5-diagnostic.md)
- [`experiments/solar-attenuation-optimization-20261221/recovery_difference.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/recovery_difference.csv)
- [`experiments/solar-attenuation-optimization-20261221/speech-dynamics.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/speech-dynamics.csv)
- [`experiments/solar-attenuation-optimization-20261221/speech-dynamics.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/speech-dynamics.md)
- [`experiments/solar-attenuation-optimization-20261221/validation_acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/validation_acoustic.csv)
- [`experiments/solar-attenuation-optimization-20261221/validation_acoustic_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/validation_acoustic_summary.csv)
- [`experiments/solar-attenuation-optimization-20261221/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-attenuation-optimization-20261221/weighted.csv)
- [`experiments/solar-coherence-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-coherence-20261220/REPORT.md)
- [`experiments/solar-coherence-20261220/acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-coherence-20261220/acoustic.csv)
- [`experiments/solar-coherence-20261220/coherence_diagnostic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-coherence-20261220/coherence_diagnostic.csv)
- [`experiments/solar-coherence-20261220/joint_acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-coherence-20261220/joint_acoustic.csv)
- [`experiments/solar-coherence-20261220/new_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-coherence-20261220/new_counts.csv)
- [`experiments/solar-coherence-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-coherence-20261220/per_snr.csv)
- [`experiments/solar-coherence-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-coherence-20261220/weighted.csv)
- [`experiments/solar-collective-20261221/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-collective-20261221/README.md)
- [`experiments/solar-collective-20261221/collective_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-collective-20261221/collective_weighted.csv)
- [`experiments/solar-collective-20261221/envelope_halves.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-collective-20261221/envelope_halves.csv)
- [`experiments/solar-collective-20261221/stress_corrected.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-collective-20261221/stress_corrected.csv)
- [`experiments/solar-dpdf-interaction-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-dpdf-interaction-20261220/REPORT.md)
- [`experiments/solar-dpdf-interaction-20261220/solar_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-dpdf-interaction-20261220/solar_counts.csv)
- [`experiments/solar-dpdf-interaction-20261220/solar_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-dpdf-interaction-20261220/solar_per_snr.csv)
- [`experiments/solar-dpdf-interaction-20261220/solar_update_diagnostics.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-dpdf-interaction-20261220/solar_update_diagnostics.csv)
- [`experiments/solar-dpdf-interaction-20261220/solar_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-dpdf-interaction-20261220/solar_weighted.csv)
- [`experiments/solar-fast-acquisition-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-fast-acquisition-20261220/README.md)
- [`experiments/solar-fast-acquisition-20261220/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-fast-acquisition-20261220/summary.csv)
- [`experiments/solar-lattice-stability-20261220/PROTOCOL.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-lattice-stability-20261220/PROTOCOL.md)
- [`experiments/solar-lattice-stability-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-lattice-stability-20261220/REPORT.md)
- [`experiments/solar-lattice-stability-20261220/fixed_bank.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-lattice-stability-20261220/fixed_bank.csv)
- [`experiments/solar-lattice-stability-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-lattice-stability-20261220/per_snr.csv)
- [`experiments/solar-lattice-stability-20261220/selected_lines.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-lattice-stability-20261220/selected_lines.csv)
- [`experiments/solar-lattice-stability-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-lattice-stability-20261220/weighted.csv)
- [`experiments/solar-speech-recovery-20261221/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-speech-recovery-20261221/README.md)
- [`experiments/solar-speech-recovery-20261221/pulse_acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-speech-recovery-20261221/pulse_acoustic.csv)
- [`experiments/solar-speech-recovery-20261221/pulse_phase.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-speech-recovery-20261221/pulse_phase.csv)
- [`experiments/solar-speech-recovery-20261221/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-speech-recovery-20261221/summary.csv)
- [`experiments/solar-speech-recovery-20261221/temporal_acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-attenuation-optimization-20261221/experiments/solar-speech-recovery-20261221/temporal_acoustic.csv)

### [experiment/solar-collective-20261221](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-collective-20261221)
- [`experiments/app-adaptation-taper-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-adaptation-taper-20261220/README.md)
- [`experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md)
- [`experiments/app-adaptation-taper-20261220/taper_bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-adaptation-taper-20261220/taper_bootstrap.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-adaptation-taper-20261220/taper_by_snr.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv)
- [`experiments/app-adaptation-taper-20261220/taper_screen.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-adaptation-taper-20261220/taper_screen.csv)
- [`experiments/app-adaptation-taper-20261220/taper_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-adaptation-taper-20261220/taper_weighted.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-adaptation-factorial-20261219/README.md)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv)
- [`experiments/app-fft-large-validation-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-large-validation-20261219/README.md)
- [`experiments/app-fft-large-validation-20261219/bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-large-validation-20261219/bootstrap.csv)
- [`experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-large-validation-20261219/counts.csv)
- [`experiments/app-fft-large-validation-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-large-validation-20261219/per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-fft-large-validation-20261219/weighted.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-mvdr-smooth-dial-20261219/README.md)
- [`experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv)
- [`experiments/app-mvdr-wrr-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-mvdr-wrr-20261219/README.md)
- [`experiments/app-mvdr-wrr-20261219/paired_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-mvdr-wrr-20261219/paired_counts.csv)
- [`experiments/app-mvdr-wrr-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-mvdr-wrr-20261219/per_snr.csv)
- [`experiments/app-mvdr-wrr-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/app-mvdr-wrr-20261219/weighted.csv)
- [`experiments/hf-eval-v1-20261220/ARTIFACTS.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/hf-eval-v1-20261220/ARTIFACTS.md)
- [`experiments/hf-eval-v1-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/hf-eval-v1-20261220/README.md)
- [`experiments/hf-eval-v1-benchmark-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/hf-eval-v1-benchmark-20261220/REPORT.md)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/hf-eval-v1-benchmark-20261220/neural_counts.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/hf-eval-v1-benchmark-20261220/neural_per_snr.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/hf-eval-v1-benchmark-20261220/neural_weighted.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/hf-eval-v1-benchmark-20261220/per_snr.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/hf-eval-v1-benchmark-20261220/weighted.csv)
- [`experiments/solar-coherence-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-coherence-20261220/REPORT.md)
- [`experiments/solar-coherence-20261220/acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-coherence-20261220/acoustic.csv)
- [`experiments/solar-coherence-20261220/coherence_diagnostic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-coherence-20261220/coherence_diagnostic.csv)
- [`experiments/solar-coherence-20261220/joint_acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-coherence-20261220/joint_acoustic.csv)
- [`experiments/solar-coherence-20261220/new_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-coherence-20261220/new_counts.csv)
- [`experiments/solar-coherence-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-coherence-20261220/per_snr.csv)
- [`experiments/solar-coherence-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-coherence-20261220/weighted.csv)
- [`experiments/solar-collective-20261221/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-collective-20261221/README.md)
- [`experiments/solar-collective-20261221/collective_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-collective-20261221/collective_weighted.csv)
- [`experiments/solar-collective-20261221/envelope_halves.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-collective-20261221/envelope_halves.csv)
- [`experiments/solar-collective-20261221/stress_corrected.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-collective-20261221/stress_corrected.csv)
- [`experiments/solar-dpdf-interaction-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-dpdf-interaction-20261220/REPORT.md)
- [`experiments/solar-dpdf-interaction-20261220/solar_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-dpdf-interaction-20261220/solar_counts.csv)
- [`experiments/solar-dpdf-interaction-20261220/solar_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-dpdf-interaction-20261220/solar_per_snr.csv)
- [`experiments/solar-dpdf-interaction-20261220/solar_update_diagnostics.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-dpdf-interaction-20261220/solar_update_diagnostics.csv)
- [`experiments/solar-dpdf-interaction-20261220/solar_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-dpdf-interaction-20261220/solar_weighted.csv)
- [`experiments/solar-fast-acquisition-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-fast-acquisition-20261220/README.md)
- [`experiments/solar-fast-acquisition-20261220/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-fast-acquisition-20261220/summary.csv)
- [`experiments/solar-lattice-stability-20261220/PROTOCOL.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-lattice-stability-20261220/PROTOCOL.md)
- [`experiments/solar-lattice-stability-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-lattice-stability-20261220/REPORT.md)
- [`experiments/solar-lattice-stability-20261220/fixed_bank.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-lattice-stability-20261220/fixed_bank.csv)
- [`experiments/solar-lattice-stability-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-lattice-stability-20261220/per_snr.csv)
- [`experiments/solar-lattice-stability-20261220/selected_lines.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-lattice-stability-20261220/selected_lines.csv)
- [`experiments/solar-lattice-stability-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-collective-20261221/experiments/solar-lattice-stability-20261220/weighted.csv)

### [experiment/solar-speech-recovery-20261221](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-speech-recovery-20261221)
- [`experiments/app-adaptation-taper-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-adaptation-taper-20261220/README.md)
- [`experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md)
- [`experiments/app-adaptation-taper-20261220/taper_bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-adaptation-taper-20261220/taper_bootstrap.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-adaptation-taper-20261220/taper_by_snr.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv)
- [`experiments/app-adaptation-taper-20261220/taper_screen.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-adaptation-taper-20261220/taper_screen.csv)
- [`experiments/app-adaptation-taper-20261220/taper_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-adaptation-taper-20261220/taper_weighted.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-adaptation-factorial-20261219/README.md)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv)
- [`experiments/app-fft-large-validation-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-large-validation-20261219/README.md)
- [`experiments/app-fft-large-validation-20261219/bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-large-validation-20261219/bootstrap.csv)
- [`experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-large-validation-20261219/counts.csv)
- [`experiments/app-fft-large-validation-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-large-validation-20261219/per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-fft-large-validation-20261219/weighted.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-mvdr-smooth-dial-20261219/README.md)
- [`experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv)
- [`experiments/app-mvdr-wrr-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-mvdr-wrr-20261219/README.md)
- [`experiments/app-mvdr-wrr-20261219/paired_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-mvdr-wrr-20261219/paired_counts.csv)
- [`experiments/app-mvdr-wrr-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-mvdr-wrr-20261219/per_snr.csv)
- [`experiments/app-mvdr-wrr-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/app-mvdr-wrr-20261219/weighted.csv)
- [`experiments/hf-eval-v1-20261220/ARTIFACTS.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/hf-eval-v1-20261220/ARTIFACTS.md)
- [`experiments/hf-eval-v1-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/hf-eval-v1-20261220/README.md)
- [`experiments/hf-eval-v1-benchmark-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/hf-eval-v1-benchmark-20261220/REPORT.md)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/hf-eval-v1-benchmark-20261220/neural_counts.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/hf-eval-v1-benchmark-20261220/neural_per_snr.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/hf-eval-v1-benchmark-20261220/neural_weighted.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/hf-eval-v1-benchmark-20261220/per_snr.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/hf-eval-v1-benchmark-20261220/weighted.csv)
- [`experiments/solar-coherence-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-coherence-20261220/REPORT.md)
- [`experiments/solar-coherence-20261220/acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-coherence-20261220/acoustic.csv)
- [`experiments/solar-coherence-20261220/coherence_diagnostic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-coherence-20261220/coherence_diagnostic.csv)
- [`experiments/solar-coherence-20261220/joint_acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-coherence-20261220/joint_acoustic.csv)
- [`experiments/solar-coherence-20261220/new_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-coherence-20261220/new_counts.csv)
- [`experiments/solar-coherence-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-coherence-20261220/per_snr.csv)
- [`experiments/solar-coherence-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-coherence-20261220/weighted.csv)
- [`experiments/solar-collective-20261221/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-collective-20261221/README.md)
- [`experiments/solar-collective-20261221/collective_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-collective-20261221/collective_weighted.csv)
- [`experiments/solar-collective-20261221/envelope_halves.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-collective-20261221/envelope_halves.csv)
- [`experiments/solar-collective-20261221/stress_corrected.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-collective-20261221/stress_corrected.csv)
- [`experiments/solar-dpdf-interaction-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-dpdf-interaction-20261220/REPORT.md)
- [`experiments/solar-dpdf-interaction-20261220/solar_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-dpdf-interaction-20261220/solar_counts.csv)
- [`experiments/solar-dpdf-interaction-20261220/solar_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-dpdf-interaction-20261220/solar_per_snr.csv)
- [`experiments/solar-dpdf-interaction-20261220/solar_update_diagnostics.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-dpdf-interaction-20261220/solar_update_diagnostics.csv)
- [`experiments/solar-dpdf-interaction-20261220/solar_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-dpdf-interaction-20261220/solar_weighted.csv)
- [`experiments/solar-fast-acquisition-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-fast-acquisition-20261220/README.md)
- [`experiments/solar-fast-acquisition-20261220/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-fast-acquisition-20261220/summary.csv)
- [`experiments/solar-lattice-stability-20261220/PROTOCOL.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-lattice-stability-20261220/PROTOCOL.md)
- [`experiments/solar-lattice-stability-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-lattice-stability-20261220/REPORT.md)
- [`experiments/solar-lattice-stability-20261220/fixed_bank.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-lattice-stability-20261220/fixed_bank.csv)
- [`experiments/solar-lattice-stability-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-lattice-stability-20261220/per_snr.csv)
- [`experiments/solar-lattice-stability-20261220/selected_lines.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-lattice-stability-20261220/selected_lines.csv)
- [`experiments/solar-lattice-stability-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-lattice-stability-20261220/weighted.csv)
- [`experiments/solar-speech-recovery-20261221/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-speech-recovery-20261221/README.md)
- [`experiments/solar-speech-recovery-20261221/pulse_acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-speech-recovery-20261221/pulse_acoustic.csv)
- [`experiments/solar-speech-recovery-20261221/pulse_phase.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-speech-recovery-20261221/pulse_phase.csv)
- [`experiments/solar-speech-recovery-20261221/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-speech-recovery-20261221/summary.csv)
- [`experiments/solar-speech-recovery-20261221/temporal_acoustic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/solar-speech-recovery-20261221/experiments/solar-speech-recovery-20261221/temporal_acoustic.csv)

### [experiment/hf-eval-v1-20261220](https://github.com/mbiehl66/SSB-Lab/tree/experiment/hf-eval-v1-20261220)
- [`experiments/app-adaptation-taper-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-adaptation-taper-20261220/README.md)
- [`experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md)
- [`experiments/app-adaptation-taper-20261220/taper_bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-adaptation-taper-20261220/taper_bootstrap.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-adaptation-taper-20261220/taper_by_snr.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv)
- [`experiments/app-adaptation-taper-20261220/taper_screen.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-adaptation-taper-20261220/taper_screen.csv)
- [`experiments/app-adaptation-taper-20261220/taper_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-adaptation-taper-20261220/taper_weighted.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-adaptation-factorial-20261219/README.md)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv)
- [`experiments/app-fft-large-validation-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-large-validation-20261219/README.md)
- [`experiments/app-fft-large-validation-20261219/bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-large-validation-20261219/bootstrap.csv)
- [`experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-large-validation-20261219/counts.csv)
- [`experiments/app-fft-large-validation-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-large-validation-20261219/per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-fft-large-validation-20261219/weighted.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-mvdr-smooth-dial-20261219/README.md)
- [`experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv)
- [`experiments/app-mvdr-wrr-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-mvdr-wrr-20261219/README.md)
- [`experiments/app-mvdr-wrr-20261219/paired_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-mvdr-wrr-20261219/paired_counts.csv)
- [`experiments/app-mvdr-wrr-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-mvdr-wrr-20261219/per_snr.csv)
- [`experiments/app-mvdr-wrr-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/app-mvdr-wrr-20261219/weighted.csv)
- [`experiments/hf-eval-v1-20261220/ARCHIVE_RECOVERY.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/hf-eval-v1-20261220/ARCHIVE_RECOVERY.md)
- [`experiments/hf-eval-v1-20261220/ARTIFACTS.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/hf-eval-v1-20261220/ARTIFACTS.md)
- [`experiments/hf-eval-v1-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-20261220/experiments/hf-eval-v1-20261220/README.md)

### [experiment/hf-eval-v1-benchmark-20261220](https://github.com/mbiehl66/SSB-Lab/tree/experiment/hf-eval-v1-benchmark-20261220)
- [`experiments/app-adaptation-taper-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-adaptation-taper-20261220/README.md)
- [`experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-adaptation-taper-20261220/TAPER_PROTOCOL.md)
- [`experiments/app-adaptation-taper-20261220/taper_bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-adaptation-taper-20261220/taper_bootstrap.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-adaptation-taper-20261220/taper_by_snr.csv)
- [`experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-adaptation-taper-20261220/taper_by_snr_equal.csv)
- [`experiments/app-adaptation-taper-20261220/taper_screen.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-adaptation-taper-20261220/taper_screen.csv)
- [`experiments/app-adaptation-taper-20261220/taper_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-adaptation-taper-20261220/taper_weighted.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-adaptation-factorial-20261219/README.md)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-adaptation-factorial-20261219/factorial_counts.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-adaptation-factorial-20261219/factorial_per_snr.csv)
- [`experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-adaptation-factorial-20261219/factorial_weighted.csv)
- [`experiments/app-fft-large-validation-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-large-validation-20261219/README.md)
- [`experiments/app-fft-large-validation-20261219/bootstrap.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-large-validation-20261219/bootstrap.csv)
- [`experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-large-validation-20261219/bootstrap_per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-large-validation-20261219/counts.csv)
- [`experiments/app-fft-large-validation-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-large-validation-20261219/per_snr.csv)
- [`experiments/app-fft-large-validation-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-fft-large-validation-20261219/weighted.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-mvdr-smooth-dial-20261219/README.md)
- [`experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-mvdr-smooth-dial-20261219/screen_summary.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-mvdr-smooth-dial-20261219/validation_per_snr.csv)
- [`experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-mvdr-smooth-dial-20261219/validation_weighted.csv)
- [`experiments/app-mvdr-wrr-20261219/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-mvdr-wrr-20261219/README.md)
- [`experiments/app-mvdr-wrr-20261219/paired_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-mvdr-wrr-20261219/paired_counts.csv)
- [`experiments/app-mvdr-wrr-20261219/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-mvdr-wrr-20261219/per_snr.csv)
- [`experiments/app-mvdr-wrr-20261219/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/app-mvdr-wrr-20261219/weighted.csv)
- [`experiments/hf-eval-v1-20261220/ARTIFACTS.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/hf-eval-v1-20261220/ARTIFACTS.md)
- [`experiments/hf-eval-v1-20261220/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/hf-eval-v1-20261220/README.md)
- [`experiments/hf-eval-v1-benchmark-20261220/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/hf-eval-v1-benchmark-20261220/REPORT.md)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/hf-eval-v1-benchmark-20261220/neural_counts.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/hf-eval-v1-benchmark-20261220/neural_per_snr.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/neural_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/hf-eval-v1-benchmark-20261220/neural_weighted.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/per_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/hf-eval-v1-benchmark-20261220/per_snr.csv)
- [`experiments/hf-eval-v1-benchmark-20261220/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/hf-eval-v1-benchmark-20261220/experiments/hf-eval-v1-benchmark-20261220/weighted.csv)

### [experiment/multiframe-wiener-20261217](https://github.com/mbiehl66/SSB-Lab/tree/experiment/multiframe-wiener-20261217)
- [`experiments/local-speech-evidence-20261216/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/local-speech-evidence-20261216/REPORT.md)
- [`experiments/multiframe-wiener-20261217/INTERIM.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/INTERIM.md)
- [`experiments/multiframe-wiener-20261217/extreme-snr-oracle/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/extreme-snr-oracle/REPORT.md)
- [`experiments/multiframe-wiener-20261217/extreme-snr-oracle/pooled_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/extreme-snr-oracle/pooled_counts.csv)
- [`experiments/multiframe-wiener-20261217/frequency-resolution-isolation/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/frequency-resolution-isolation/REPORT.md)
- [`experiments/multiframe-wiener-20261217/frequency-resolution-isolation/pooled_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/frequency-resolution-isolation/pooled_counts.csv)
- [`experiments/multiframe-wiener-20261217/frequency-resolution-isolation/pooled_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/frequency-resolution-isolation/pooled_weighted.csv)
- [`experiments/multiframe-wiener-20261217/hf-eval-access-smoke/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/hf-eval-access-smoke/REPORT.md)
- [`experiments/multiframe-wiener-20261217/hf-eval-access-smoke/smoke_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/hf-eval-access-smoke/smoke_counts.csv)
- [`experiments/multiframe-wiener-20261217/hf-psd-wet/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/hf-psd-wet/REPORT.md)
- [`experiments/multiframe-wiener-20261217/hf-psd-wet/impairment_WRR.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/hf-psd-wet/impairment_WRR.csv)
- [`experiments/multiframe-wiener-20261217/hf-psd-wet/pooled_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/hf-psd-wet/pooled_counts.csv)
- [`experiments/multiframe-wiener-20261217/hf-psd-wet/weighted_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/hf-psd-wet/weighted_summary.csv)
- [`experiments/multiframe-wiener-20261217/hf-wet-qsb/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/hf-wet-qsb/REPORT.md)
- [`experiments/multiframe-wiener-20261217/hf-wet-qsb/pooled_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/hf-wet-qsb/pooled_counts.csv)
- [`experiments/multiframe-wiener-20261217/hf-wet-qsb/weighted_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/hf-wet-qsb/weighted_summary.csv)
- [`experiments/multiframe-wiener-20261217/historical-filter-revisit/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/historical-filter-revisit/REPORT.md)
- [`experiments/multiframe-wiener-20261217/historical-filter-revisit/pooled_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/historical-filter-revisit/pooled_counts.csv)
- [`experiments/multiframe-wiener-20261217/historical-filter-revisit/pooled_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/historical-filter-revisit/pooled_weighted.csv)
- [`experiments/multiframe-wiener-20261217/optimization/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/optimization/REPORT.md)
- [`experiments/multiframe-wiener-20261217/ratio-mask-screen/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/ratio-mask-screen/REPORT.md)
- [`experiments/multiframe-wiener-20261217/ratio-mask-screen/pooled_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/ratio-mask-screen/pooled_counts.csv)
- [`experiments/multiframe-wiener-20261217/ratio-mask-screen/weighted_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/ratio-mask-screen/weighted_summary.csv)
- [`experiments/multiframe-wiener-20261217/regularized/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/regularized/REPORT.md)
- [`experiments/multiframe-wiener-20261217/robustness/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/robustness/REPORT.md)
- [`experiments/multiframe-wiener-20261217/smooth-dial/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/smooth-dial/REPORT.md)
- [`experiments/multiframe-wiener-20261217/smooth-dial/smoothness_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/smooth-dial/smoothness_summary.csv)
- [`experiments/multiframe-wiener-20261217/smooth-dial/wrr_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/smooth-dial/wrr_summary.csv)
- [`experiments/multiframe-wiener-20261217/speech-noise-decomposition/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/speech-noise-decomposition/REPORT.md)
- [`experiments/multiframe-wiener-20261217/speech-noise-decomposition/selected_means.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/speech-noise-decomposition/selected_means.csv)
- [`experiments/multiframe-wiener-20261217/symmetric-dial/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/symmetric-dial/REPORT.md)
- [`experiments/multiframe-wiener-20261217/wiener-attenuation-match/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/wiener-attenuation-match/REPORT.md)
- [`experiments/multiframe-wiener-20261217/wiener-attenuation-match/pooled_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/wiener-attenuation-match/pooled_counts.csv)
- [`experiments/multiframe-wiener-20261217/wiener-attenuation-match/weighted_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/wiener-attenuation-match/weighted_summary.csv)
- [`experiments/multiframe-wiener-20261217/wiener-followup/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/wiener-followup/REPORT.md)
- [`experiments/multiframe-wiener-20261217/wiener-followup/development_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/wiener-followup/development_summary.csv)
- [`experiments/multiframe-wiener-20261217/wiener-followup/minus10_adjustment.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/wiener-followup/minus10_adjustment.csv)
- [`experiments/multiframe-wiener-20261217/wiener-followup/pooled_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/wiener-followup/pooled_counts.csv)
- [`experiments/multiframe-wiener-20261217/wiener-followup/validation_counts.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/wiener-followup/validation_counts.csv)
- [`experiments/multiframe-wiener-20261217/wiener-followup/weighted_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/multiframe-wiener-20261217/wiener-followup/weighted_summary.csv)
- [`experiments/oracle-context-specialists-20261217/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/oracle-context-specialists-20261217/REPORT.md)
- [`experiments/oracle-mask-estimator-20261216/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/oracle-mask-estimator-20261216/REPORT.md)
- [`experiments/spectral-adaptive-gate-20261214/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-adaptive-gate-20261214/REPORT.md)
- [`experiments/spectral-adaptive-gate-20261214/observations.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-adaptive-gate-20261214/observations.csv)
- [`experiments/spectral-adaptive-gate-20261214/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-adaptive-gate-20261214/summary.csv)
- [`experiments/spectral-adaptive-psd-dd-20261214/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-adaptive-psd-dd-20261214/REPORT.md)
- [`experiments/spectral-adaptive-psd-dd-20261214/initial_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-adaptive-psd-dd-20261214/initial_summary.csv)
- [`experiments/spectral-adaptive-psd-dd-20261214/initial_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-adaptive-psd-dd-20261214/initial_weighted.csv)
- [`experiments/spectral-adaptive-psd-dd-20261214/observations.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-adaptive-psd-dd-20261214/observations.csv)
- [`experiments/spectral-adaptive-psd-dd-20261214/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-adaptive-psd-dd-20261214/summary.csv)
- [`experiments/spectral-adaptive-psd-dd-20261214/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-adaptive-psd-dd-20261214/weighted.csv)
- [`experiments/spectral-consonant-protection-20261215/PARTIAL_REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-consonant-protection-20261215/PARTIAL_REPORT.md)
- [`experiments/spectral-consonant-protection-20261215/partial_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-consonant-protection-20261215/partial_summary.csv)
- [`experiments/spectral-consonant-protection-20261215/selective/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-consonant-protection-20261215/selective/REPORT.md)
- [`experiments/spectral-consonant-protection-20261215/selective/paired.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-consonant-protection-20261215/selective/paired.csv)
- [`experiments/spectral-consonant-protection-20261215/selective/run.py`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-consonant-protection-20261215/selective/run.py)
- [`experiments/spectral-high-snr-20261214/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/REPORT.md)
- [`experiments/spectral-high-snr-20261214/dial_fixed_snr.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/dial_fixed_snr.csv)
- [`experiments/spectral-high-snr-20261214/dial_validation.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/dial_validation.csv)
- [`experiments/spectral-high-snr-20261214/dial_validation_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/dial_validation_summary.csv)
- [`experiments/spectral-high-snr-20261214/wrr/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/wrr/REPORT.md)
- [`experiments/spectral-high-snr-20261214/wrr/all_observations.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/wrr/all_observations.csv)
- [`experiments/spectral-high-snr-20261214/wrr/dev_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/wrr/dev_summary.csv)
- [`experiments/spectral-high-snr-20261214/wrr/mid_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/wrr/mid_summary.csv)
- [`experiments/spectral-high-snr-20261214/wrr/pooled.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/wrr/pooled.csv)
- [`experiments/spectral-high-snr-20261214/wrr/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/wrr/summary.csv)
- [`experiments/spectral-high-snr-20261214/wrr/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-high-snr-20261214/wrr/weighted.csv)
- [`experiments/spectral-low-snr-gate-calibration-20261214/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-low-snr-gate-calibration-20261214/REPORT.md)
- [`experiments/spectral-low-snr-gate-calibration-20261214/all_observations.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-low-snr-gate-calibration-20261214/all_observations.csv)
- [`experiments/spectral-low-snr-gate-calibration-20261214/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-low-snr-gate-calibration-20261214/summary.csv)
- [`experiments/spectral-multires-limiter-20261215/LIMITER_REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multires-limiter-20261215/LIMITER_REPORT.md)
- [`experiments/spectral-multires-limiter-20261215/limiter_dial.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multires-limiter-20261215/limiter_dial.csv)
- [`experiments/spectral-multires-limiter-20261215/limiter_observations.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multires-limiter-20261215/limiter_observations.csv)
- [`experiments/spectral-multires-limiter-20261215/limiter_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multires-limiter-20261215/limiter_summary.csv)
- [`experiments/spectral-multires-limiter-20261215/limiter_weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multires-limiter-20261215/limiter_weighted.csv)
- [`experiments/spectral-multiresolution-20261215/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multiresolution-20261215/REPORT.md)
- [`experiments/spectral-multiresolution-20261215/dial.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multiresolution-20261215/dial.csv)
- [`experiments/spectral-multiresolution-20261215/observations.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multiresolution-20261215/observations.csv)
- [`experiments/spectral-multiresolution-20261215/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multiresolution-20261215/summary.csv)
- [`experiments/spectral-multiresolution-20261215/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-multiresolution-20261215/weighted.csv)
- [`experiments/spectral-oracle-tracking-pitch-20261216/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-oracle-tracking-pitch-20261216/REPORT.md)
- [`experiments/spectral-qsb-20261215/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-qsb-20261215/REPORT.md)
- [`experiments/spectral-qsb-20261215/observations.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-qsb-20261215/observations.csv)
- [`experiments/spectral-qsb-20261215/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-qsb-20261215/summary.csv)
- [`experiments/spectral-qsb-20261215/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-qsb-20261215/weighted.csv)
- [`experiments/spectral-smooth-dial-20261214/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-smooth-dial-20261214/REPORT.md)
- [`experiments/spectral-smooth-dial-20261214/dial.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-smooth-dial-20261214/dial.csv)
- [`experiments/spectral-smooth-dial-20261214/monotonic.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-smooth-dial-20261214/monotonic.csv)
- [`experiments/spectral-smooth-dial-20261214/summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-smooth-dial-20261214/summary.csv)
- [`experiments/spectral-smooth-dial-20261214/weighted.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-smooth-dial-20261214/weighted.csv)
- [`experiments/spectral-smooth-dial-20261214/wrr_observations.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-smooth-dial-20261214/wrr_observations.csv)
- [`experiments/spectral-smooth-dial-20261214/wrr_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-smooth-dial-20261214/wrr_summary.csv)
- [`experiments/spectral-soft-gate-20261214/REPORT.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-soft-gate-20261214/REPORT.md)
- [`experiments/spectral-soft-gate-20261214/all_observations.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-soft-gate-20261214/all_observations.csv)
- [`experiments/spectral-soft-gate-20261214/dev_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-soft-gate-20261214/dev_summary.csv)
- [`experiments/spectral-soft-gate-20261214/mid_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-soft-gate-20261214/mid_summary.csv)
- [`experiments/spectral-soft-gate-20261214/validation_summary.csv`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/multiframe-wiener-20261217/experiments/spectral-soft-gate-20261214/validation_summary.csv)

### [experiment/ic7300-solar-8k-20261221](https://github.com/mbiehl66/SSB-Lab/tree/experiment/ic7300-solar-8k-20261221)
- [`experiments/ic7300-solar-8k-20261221/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-solar-8k-20261221/experiments/ic7300-solar-8k-20261221/README.md)
- [`firmware/ic7300/nr_mvdr/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-solar-8k-20261221/firmware/ic7300/nr_mvdr/README.md)
- [`firmware/ic7300/nr_mvdr/nr_mvdr.c`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-solar-8k-20261221/firmware/ic7300/nr_mvdr/nr_mvdr.c)
- [`firmware/ic7300/nr_mvdr/nr_mvdr.h`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-solar-8k-20261221/firmware/ic7300/nr_mvdr/nr_mvdr.h)
- [`firmware/ic7300/nr_mvdr/state_size.c`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-solar-8k-20261221/firmware/ic7300/nr_mvdr/state_size.c)
- [`firmware/ic7300/nr_mvdr/test_nr_mvdr.c`](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-solar-8k-20261221/firmware/ic7300/nr_mvdr/test_nr_mvdr.c)

### [software/ic7300-nr-mvdr](https://github.com/mbiehl66/SSB-Lab/tree/software/ic7300-nr-mvdr)
- [`firmware/ic7300/nr_mvdr/README.md`](https://github.com/mbiehl66/SSB-Lab/blob/software/ic7300-nr-mvdr/firmware/ic7300/nr_mvdr/README.md)
- [`firmware/ic7300/nr_mvdr/nr_mvdr.c`](https://github.com/mbiehl66/SSB-Lab/blob/software/ic7300-nr-mvdr/firmware/ic7300/nr_mvdr/nr_mvdr.c)
- [`firmware/ic7300/nr_mvdr/nr_mvdr.h`](https://github.com/mbiehl66/SSB-Lab/blob/software/ic7300-nr-mvdr/firmware/ic7300/nr_mvdr/nr_mvdr.h)
- [`firmware/ic7300/nr_mvdr/state_size.c`](https://github.com/mbiehl66/SSB-Lab/blob/software/ic7300-nr-mvdr/firmware/ic7300/nr_mvdr/state_size.c)
- [`firmware/ic7300/nr_mvdr/test_nr_mvdr.c`](https://github.com/mbiehl66/SSB-Lab/blob/software/ic7300-nr-mvdr/firmware/ic7300/nr_mvdr/test_nr_mvdr.c)

### [experiment/ic7300-furnace-solar-8k-20261223](https://github.com/mbiehl66/SSB-Lab/tree/experiment/ic7300-furnace-solar-8k-20261223)

- [8 kHz furnace detector and real solar acquisition](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-furnace-solar-8k-20261223/experiments/ic7300-furnace-solar-8k-20261223/README.md) — remote commit fe961eca9e7ae7b3984e67d215d479d774e1d8b1; matched 100 WRR evaluations and real noise lock checks.
- [Solar fixed-bank, furnace notch cap and exact C MVDR joint evaluation](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-furnace-solar-8k-20261223/experiments/ic7300-comb-joint-20261223/README.md) — remote commit b75a3c55c0acc8036f7cd649184218e43f428615; 260 fresh recognition evaluations and 60 negative controls. Pooled H/N per SNR, weights .10/.325/.325/.20/.05; solar FFT4096 K60 65.77% weighted WRR, solar+MVDR 69.38% (insertion outliers), furnace cap16 61.43%, cap48 61.76%, furnace MVDR only 71.40%, combined cap48 69.67%. Local full bundle SHA256 bbcd4b8bc55b1850d0d921946aa6ed3297622e857c96963b2b72ff27f12935d8, commit 8dee7950029886d9fec9549db91233f1603cb30a. No software promotion; no independent interference sessions or hardware timing.

## December 23 cross-project furnace follow-up

- [Desktop detector stability and decimation](https://github.com/mbiehl66/SSB-Lab/blob/d9827bc3f23f57dcfb44ec277b27b661902086b5/experiments/furnace-wrr-decimation-20261223/furnace_wrr/README.md), [WRR summary](https://github.com/mbiehl66/SSB-Lab/blob/d9827bc3f23f57dcfb44ec277b27b661902086b5/experiments/furnace-wrr-decimation-20261223/furnace_wrr/summary.csv), [acoustic and timing data](https://github.com/mbiehl66/SSB-Lab/blob/d9827bc3f23f57dcfb44ec277b27b661902086b5/experiments/furnace-wrr-decimation-20261223/furnace_stability/noise_timing.csv). 150 recognition evaluations; confirmed Furnace 1 only. 12 kHz/1024 FFT/8 ms with 48 kHz cascade: weighted WRR 62.136% vs 62.427% original, approximately 59% lower offline total processing time (variable host timing). Exact source and results remotely archived.
- [Desktop early retirement validation](https://github.com/mbiehl66/SSB-Lab/blob/bf369dd50976e6e9c10a2f364d602497226a621d/experiments/furnace-retirement-20261223/VALIDATION.md), [summary](https://github.com/mbiehl66/SSB-Lab/blob/bf369dd50976e6e9c10a2f364d602497226a621d/experiments/furnace-retirement-20261223/validation_summary.csv), [per-SNR counts](https://github.com/mbiehl66/SSB-Lab/blob/bf369dd50976e6e9c10a2f364d602497226a621d/experiments/furnace-retirement-20261223/per_snr.csv). 60 new recognition evaluations, 90 reused matched reference scores. Threshold .05: WRR 62.184%, pause attenuation 2.047 dB vs 2.068 dB reference, 32.7% lower cascade-only time. Threshold .02: WRR 62.573%, 21.4% lower cascade time. Full hypotheses/hashes/acoustic rows in local furnace_retirement_validation_20261223.zip; remote source and new word counts verified. No production changes or combined CPU benchmark.
- [Radio furnace spacing and capacity](https://github.com/mbiehl66/SSB-Lab/blob/a6fababda8ee1a99e528c03003d6302ca5c2461b/experiments/ic7300-furnace-coverage-20261223/README.md). 8 kHz FFT1024/16ms, nominal 0–3000 Hz mean 33.77, max 47 detected peaks, median gap 80.92 Hz. Recommend provision for 64 selected slots plus retirement capacity; cap16 was tested only above 800 Hz. No full-band WRR validation. Complete local bundle hash recorded in source report.

Cross-project interpretation: desktop retirement and radio selected-notch limits are distinct optimizations; their combination is untested. Radio comb+MVDR furnace WRR 69.67% versus MVDR alone 71.40%; solar comb+MVDR 69.38% versus MVDR alone 59.96%, with combined solar insertion outliers. Investigate cascade-strength interaction and preserve separate controls. Desktop and radio absolute WRR levels are not directly comparable (different clips and CT2 versions). Keep Furnace 2 classified as unidentified RFI. No software promotion.

### Additional December 23 furnace results

- [Radio furnace full-passband and early retirement WRR pilot](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-furnace-solar-8k-20261223/experiments/ic7300-furnace-fullband-20261223/README.md) — commit 50be8ac4c79c7af4f1121a28132bc6216e30b503; 140 fresh ASR evaluations, four additional speakers, 250–3250 Hz receiver passband. Off 60.32%, 800 Hz lower bound/.05 retirement 58.56%, 500 Hz/.05 53.20%, 250 Hz/.05 49.86%. Keep 800 Hz protection and independently selectable furnace suppression; .05 retirement candidate, not validated equivalence. Maximum 48 selected teeth, 101 total including retiring slots. Local complete bundle SHA256 c682a30052614b69522cfaa549952f23a5575300a226c46f3e619a353ff13327, commit cde283a687e97e5d0e92dcceb70d14affcaa80b8.

## December 23 furnace strength and combined timing follow-up

- [Radio MVDR wet/dry pilot](https://github.com/mbiehl66/SSB-Lab/blob/e3bd33cd24b04869dcef8566f51c7f18a56e41c0/experiments/furnace-joint-strength-20261223/README.md), [weighted results](https://github.com/mbiehl66/SSB-Lab/blob/e3bd33cd24b04869dcef8566f51c7f18a56e41c0/experiments/furnace-joint-strength-20261223/summary.csv), [per-SNR](https://github.com/mbiehl66/SSB-Lab/blob/e3bd33cd24b04869dcef8566f51c7f18a56e41c0/experiments/furnace-joint-strength-20261223/per_snr.csv), [raw counts](https://github.com/mbiehl66/SSB-Lab/blob/e3bd33cd24b04869dcef8566f51c7f18a56e41c0/experiments/furnace-joint-strength-20261223/counts.csv). 80 fresh matched scores, four desktop-study speakers distinct from earlier radio pilot. MVDR alone 76.893% weighted WRR; furnace comb wet mix .25/.50/1.0 gives 74.893/73.929/68.679%, pause attenuation 18.637/19.173/19.396 versus 17.847 dB. Full comb has best -10dB WRR, but lower aggregate. No DPDF evaluation. Exact radio C kernel, manual levels fixed by SNR, not live tracking.
- [Desktop combined timing and cap](https://github.com/mbiehl66/SSB-Lab/blob/e3bd33cd24b04869dcef8566f51c7f18a56e41c0/experiments/furnace-joint-strength-20261223/CAP_RESULTS.md), [timing](https://github.com/mbiehl66/SSB-Lab/blob/e3bd33cd24b04869dcef8566f51c7f18a56e41c0/experiments/furnace-joint-strength-20261223/timing.csv), [cap results](https://github.com/mbiehl66/SSB-Lab/blob/e3bd33cd24b04869dcef8566f51c7f18a56e41c0/experiments/furnace-joint-strength-20261223/cap_summary.csv), [raw acoustic data](https://github.com/mbiehl66/SSB-Lab/blob/e3bd33cd24b04869dcef8566f51c7f18a56e41c0/experiments/furnace-joint-strength-20261223/cap_acoustic.csv). Direct noise-only timing original 83.060, 12k/8ms 31.365, plus .05 retirement 22.591 ms/audio s, 72.8% lower than original. Cap12 further reduces cascade sections by 18.55% across 30 matched mixtures, costs .122dB pause attenuation and .0665dB SNR gain. Cap WRR untested. Source and data hash-verified. No target DSP/streaming benchmark, independent furnace recording, human listening or production promotion.

- [Radio speech preservation/restoration and weaker MVDR](https://github.com/mbiehl66/SSB-Lab/blob/experiment/ic7300-furnace-solar-8k-20261223/experiments/ic7300-restoration-20261223/README.md) — commit e77b81375fd0a9d9f4e0bfdf288032fdec49fb69; 140 fresh paired ASR results. Furnace same capacity .002/.05 retirement 59.19/58.56% weighted WRR, 25.35% section-operation reduction; partial low-frequency depth .15/.35 58.56/56.73%; restoration256 59.08%. Solar comb 65.77%, restoration256/1024 60.55/61.40%; weaker combined MVDR 67.39% vs nominal 69.38%, IR 3.75% vs 106.76%. Local bundle SHA256 31eb6c1b262b3b47963e3ba251df3c2ac6922ba6cc46c902df6ee4b90be9209e, commit 1db73b2c9bb59851a8c3cb9f010927199830ab72. No production promotion, hardware timing or independent validation.

### Furnace capacity decision — 2026-12-23

Operator cautions against limiting selected notches. Retain existing selection capacity; do not promote cap12/cap16 from the restricted-band pilot. Prioritize detector decimation and early retirement, which already yielded 72.8% lower offline total processing time. For future full-passband radio work provision 64 selected slots plus separately budgeted retiring states, subject to target memory and cycle measurements; this is design guidance, not a proven capacity guarantee or implemented change. Preserve the ability to suppress significant teeth throughout the tuned passband. Evidence: [combined timing and cap experiment](https://github.com/mbiehl66/SSB-Lab/blob/e3bd33cd24b04869dcef8566f51c7f18a56e41c0/experiments/furnace-joint-strength-20261223/CAP_RESULTS.md), [radio coverage experiment](https://github.com/mbiehl66/SSB-Lab/blob/a6fababda8ee1a99e528c03003d6302ca5c2461b/experiments/ic7300-furnace-coverage-20261223/README.md). No production change.


## December 23 IC-7300 general NR publication catch-up

- [HF-EVAL v1 development baseline pilot](https://github.com/mbiehl66/SSB-Lab/blob/5329ad4a01a3132d66342f1bbc7fd941f034568e/experiments/multiframe-wiener-20261217/hf-dev-baseline/REPORT.md), [weighted results](https://github.com/mbiehl66/SSB-Lab/blob/5329ad4a01a3132d66342f1bbc7fd941f034568e/experiments/multiframe-wiener-20261217/hf-dev-baseline/weighted.csv), [per-SNR](https://github.com/mbiehl66/SSB-Lab/blob/5329ad4a01a3132d66342f1bbc7fd941f034568e/experiments/multiframe-wiener-20261217/hf-dev-baseline/by_snr.csv), [class-by-SNR](https://github.com/mbiehl66/SSB-Lab/blob/5329ad4a01a3132d66342f1bbc7fd941f034568e/experiments/multiframe-wiener-20261217/hf-dev-baseline/by_mode_snr.csv), [archive record](https://github.com/mbiehl66/SSB-Lab/blob/5329ad4a01a3132d66342f1bbc7fd941f034568e/experiments/multiframe-wiener-20261217/hf-dev-baseline/ARCHIVE.md). Original December 20 pilot: 300 fresh scores on 100 development mixtures, two speakers, all ten classes. Weighted WRR off 40.79%, spectral 46.05%, spectral/MVDR 47.02%. Original report and four summary tables verified against local Git blob hashes. Full raw data and code in local bundle; no new execution, no full-bank baseline, no production change. The original runtime used an unsupported Python/CT2 compatibility shim. Both radio holdouts untouched in this experiment; desktop benchmark separately used a primary subset, so track shared holdout exposure.

- [Radio causal speech-aware notch depth and joint MVDR](https://github.com/mbiehl66/SSB-Lab/blob/496539a4f412c5b062ab20b3123a2c6f72252e58/experiments/ic7300-speech-guard-20261223/README.md) — 260 fresh paired ASR results, four additional radio speakers. Solar fixed/35% guard/65% guard weighted WRR 54.23/58.10/55.52%, pause attenuation unchanged at 5.99dB; furnace fixed/35%/65% 61.29/59.27/60.85%. Joint fixed nominal 62.50%, guarded nominal 64.80% and guarded weak 64.92%; nominal guarded pause attenuation 20.17 vs weak 17.50dB. Causal local/global evidence with no true SNR, 48KiB solar floor history prototype. Local full bundle SHA256 308c121e809a26ae44789ec1a19917af8f4c5ec1a03d11e1fffc1d6dd0064001, commit fe127b017ed1aa482cdb22fe6b4428db19cbd28d. No software promotion, streaming or target timing.

## Branch directory

- [`app-only`](https://github.com/mbiehl66/SSB-Lab/tree/app-only)
- [`comparison/spectral-mask-dpdf8-7300-20261212`](https://github.com/mbiehl66/SSB-Lab/tree/comparison/spectral-mask-dpdf8-7300-20261212)
- [`data/solar-samples-20261221`](https://github.com/mbiehl66/SSB-Lab/tree/data/solar-samples-20261221)
- [`digital-4.3.01`](https://github.com/mbiehl66/SSB-Lab/tree/digital-4.3.01)
- [`experiment/app-adaptation-taper-20261220`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/app-adaptation-taper-20261220)
- [`experiment/app-cf-dpdf-comparison-20261214`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/app-cf-dpdf-comparison-20261214)
- [`experiment/app-fft-adaptation-factorial-20261219`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/app-fft-adaptation-factorial-20261219)
- [`experiment/app-fft-large-validation-20261219`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/app-fft-large-validation-20261219)
- [`experiment/app-mvdr-smooth-dial-20261219`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/app-mvdr-smooth-dial-20261219)
- [`experiment/app-mvdr-wrr-20261219`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/app-mvdr-wrr-20261219)
- [`experiment/audio-regression-20261215`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/audio-regression-20261215)
- [`experiment/cw-two-station-filter-benchmark-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/cw-two-station-filter-benchmark-20261122)
- [`experiment/digital-mode-noise-suppression-bench-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/digital-mode-noise-suppression-bench-20261122)
- [`experiment/digital-preset2-3-neural80-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/digital-preset2-3-neural80-20261122)
- [`experiment/dpdf2-highrange-acoustics-20261214`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/dpdf2-highrange-acoustics-20261214)
- [`experiment/full-chain-wrr-20261125`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/full-chain-wrr-20261125)
- [`experiment/furnace-modulation-20261221`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/furnace-modulation-20261221)
- [`experiment/hf-eval-v1-20261220`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/hf-eval-v1-20261220)
- [`experiment/hf-eval-v1-benchmark-20261220`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/hf-eval-v1-benchmark-20261220)
- [`experiment/ic7300-firmware-feasibility-20261213`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/ic7300-firmware-feasibility-20261213)
- [`experiment/ic7300-furnace-solar-8k-20261223`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/ic7300-furnace-solar-8k-20261223)
- [`experiment/ic7300-solar-8k-20261221`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/ic7300-solar-8k-20261221)
- [`experiment/local-speech-evidence-20261216`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/local-speech-evidence-20261216)
- [`experiment/multiframe-wiener-20261217`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/multiframe-wiener-20261217)
- [`experiment/oracle-context-specialists-20261217`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/oracle-context-specialists-20261217)
- [`experiment/oracle-mask-estimator-20261216`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/oracle-mask-estimator-20261216)
- [`experiment/psk31-63-adaptive-receiver-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/psk31-63-adaptive-receiver-20261122)
- [`experiment/psk-filter-validation-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/psk-filter-validation-20261121)
- [`experiment/psk-fixed-fir-streaming-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/psk-fixed-fir-streaming-20261122)
- [`experiment/psk-matched-filters-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/psk-matched-filters-20261121)
- [`experiment/psk-rtty-awgn-qsb-matrix-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/psk-rtty-awgn-qsb-matrix-20261121)
- [`experiment/qpsk-blind-carrier-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/qpsk-blind-carrier-20261121)
- [`experiment/qpsk-fldigi-benchmark-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/qpsk-fldigi-benchmark-20261121)
- [`experiment/qpsk-independent-audio-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/qpsk-independent-audio-20261121)
- [`experiment/qpsk-low-first-char-latency-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/qpsk-low-first-char-latency-20261122)
- [`experiment/qpsk-oracle-carrier-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/qpsk-oracle-carrier-20261121)
- [`experiment/qpsk-preamble-frequency-acquisition-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/qpsk-preamble-frequency-acquisition-20261121)
- [`experiment/qpsk-streaming-frequency-tracker-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/qpsk-streaming-frequency-tracker-20261122)
- [`experiment/qpsk-survivor-convergence-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/qpsk-survivor-convergence-20261122)
- [`experiment/qso-guard-stress-20261125`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/qso-guard-stress-20261125)
- [`experiment/rtty-frame-confidence-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/rtty-frame-confidence-20261121)
- [`experiment/rtty-front-end-grid-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/rtty-front-end-grid-20261121)
- [`experiment/rtty-soft-bit-recovery-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/rtty-soft-bit-recovery-20261121)
- [`experiment/solar-attenuation-optimization-20261221`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-attenuation-optimization-20261221)
- [`experiment/solar-coherence-20261220`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-coherence-20261220)
- [`experiment/solar-collective-20261221`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-collective-20261221)
- [`experiment/solar-dpdf-interaction-20261220`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-dpdf-interaction-20261220)
- [`experiment/solar-fast-acquisition-20261220`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-fast-acquisition-20261220)
- [`experiment/solar-lattice-stability-20261220`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-lattice-stability-20261220)
- [`experiment/solar-speech-recovery-20261221`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/solar-speech-recovery-20261221)
- [`experiment/spectral-adaptive-gate-20261214`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-adaptive-gate-20261214)
- [`experiment/spectral-adaptive-psd-dd-20261214`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-adaptive-psd-dd-20261214)
- [`experiment/spectral-consonant-protection-20261215`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-consonant-protection-20261215)
- [`experiment/spectral-high-snr-20261214`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-high-snr-20261214)
- [`experiment/spectral-low-snr-gate-calibration-20261214`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-low-snr-gate-calibration-20261214)
- [`experiment/spectral-multires-limiter-20261215`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-multires-limiter-20261215)
- [`experiment/spectral-multiresolution-20261215`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-multiresolution-20261215)
- [`experiment/spectral-oracle-tracking-pitch-20261216`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-oracle-tracking-pitch-20261216)
- [`experiment/spectral-qsb-20261215`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-qsb-20261215)
- [`experiment/spectral-smooth-dial-20261214`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-smooth-dial-20261214)
- [`experiment/spectral-soft-gate-20261214`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/spectral-soft-gate-20261214)
- [`experiment/trained-dpdf8-digital-stream-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/trained-dpdf8-digital-stream-20261122)
- [`experiment/user-upload-digital-audio-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/user-upload-digital-audio-20261121)
- [`experiment/wdsp-nnr-benchmark-20261107`](https://github.com/mbiehl66/SSB-Lab/tree/experiment/wdsp-nnr-benchmark-20261107)
- [`experiments/dpdfnet-2-8-finetune-20261108`](https://github.com/mbiehl66/SSB-Lab/tree/experiments/dpdfnet-2-8-finetune-20261108)
- [`feature/adaptive-rx-profiles-20261124`](https://github.com/mbiehl66/SSB-Lab/tree/feature/adaptive-rx-profiles-20261124)
- [`feature/compact-rx-volume-20261125`](https://github.com/mbiehl66/SSB-Lab/tree/feature/compact-rx-volume-20261125)
- [`feature/digital-bidirectional-psk-rtty-20261121`](https://github.com/mbiehl66/SSB-Lab/tree/feature/digital-bidirectional-psk-rtty-20261121)
- [`feature/low-latency-radio-server`](https://github.com/mbiehl66/SSB-Lab/tree/feature/low-latency-radio-server)
- [`feature/psk31-phase-quality-squelch-20261120`](https://github.com/mbiehl66/SSB-Lab/tree/feature/psk31-phase-quality-squelch-20261120)
- [`feature/psk31-pydigi-staging-20261120`](https://github.com/mbiehl66/SSB-Lab/tree/feature/psk31-pydigi-staging-20261120)
- [`feature/psk31-recorded-and-long-tests-20261120`](https://github.com/mbiehl66/SSB-Lab/tree/feature/psk31-recorded-and-long-tests-20261120)
- [`feature/rtty-contest-locked-pair-cf1-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/feature/rtty-contest-locked-pair-cf1-20261122)
- [`feature/rtty-pydigi-framing-fix-20261120`](https://github.com/mbiehl66/SSB-Lab/tree/feature/rtty-pydigi-framing-fix-20261120)
- [`feature/shared-rx-output-20261125`](https://github.com/mbiehl66/SSB-Lab/tree/feature/shared-rx-output-20261125)
- [`feature/thin-client-4.6`](https://github.com/mbiehl66/SSB-Lab/tree/feature/thin-client-4.6)
- [`fix/live-radio-controls-20261127`](https://github.com/mbiehl66/SSB-Lab/tree/fix/live-radio-controls-20261127)
- [`integration/receiver-digital-20261126`](https://github.com/mbiehl66/SSB-Lab/tree/integration/receiver-digital-20261126)
- [`main`](https://github.com/mbiehl66/SSB-Lab/tree/main)
- [`refactor/modular-ui-and-digital-modes-20261122`](https://github.com/mbiehl66/SSB-Lab/tree/refactor/modular-ui-and-digital-modes-20261122)
- [`server-audio-capture`](https://github.com/mbiehl66/SSB-Lab/tree/server-audio-capture)
- [`software/ic7300-nr-mvdr`](https://github.com/mbiehl66/SSB-Lab/tree/software/ic7300-nr-mvdr)

## Maintenance

Update this index on main whenever a new experiment, dataset or accepted software decision is recorded. Record exact ref and paths, protocols, result tables, archive locations and hashes. Keep experimental and software changes on their appropriate branches. Distinguish GitHub-hosted data from Library/local artifacts; do not redistribute unauthorized recordings. Preserve existing evidence and metric definitions.

## 2026-12-23 interference update

- [AFN / furnace / solar order: 260 WRR and 114 acoustic comparisons](https://github.com/mbiehl66/SSB-Lab/tree/bbadb901c03092a63c0f9a88a34ffc1f7063e25d/experiments/afn-comb-order-20261223). Preferred residual order furnace → solar → AFN; independent switches. Integration pending.
- [Furnace experiment branch](https://github.com/mbiehl66/SSB-Lab/tree/bbadb901c03092a63c0f9a88a34ffc1f7063e25d) includes retirement, decimation, joint strength and interaction experiments.
- [Solar collective evidence](https://github.com/mbiehl66/SSB-Lab/tree/724b7c3ad1e050f7a9200d438dd7d143c35b2fdb/experiments/solar-collective-20261221).
- Production solar incremental update: strongest 60 verified teeth, nominal 8 Hz plus user margin, full requested depth; existing acquisition and shared bank retained. Shared merge ceiling raised to 60; downstream limits and global wet strength remain. Not the complete collective detector; no new browser or WRR validation. Sequential integration branch remains pending.

- Solar fast acquisition production port: 8 hits, 25% lattice energy, at least 12 selected lines, four consecutive scans with 75% track overlap, 12-scan expiry; conservative solo fallback retained. This is a partial port of the fast-acquisition report, not the fixed-bank/tuning-aware or dual-family collective prototype. No new runtime or WRR validation.

## SSB residual interference integration — 2026-12-24

[Matched replay and collective solar candidate](https://github.com/mbiehl66/SSB-Lab/tree/experiment/ssb-residual-integration-20261224/experiments/ssb-residual-integration-20261224) · [final replay and results](https://github.com/mbiehl66/SSB-Lab/commit/edda5c2b1eca114abe6bc8099428d13a1fb7f666). The application now uses causal furnace → solar → AFN analysis, independent notch budgets, and a 12 kHz furnace detector at 48 kHz context rate. The collective solar candidate remains experimental. The experiment report records the short-context WRR protocol and limitations. Five worklet regression tests and generated bundle checks passed. Real browser and radio validation remain outstanding.

The [maintained implementation](https://github.com/mbiehl66/SSB-Lab/commit/742af1388540a7d390c75a43233cf25d3f95de5b) retains original solar tracking. Matched pilot weighted WRR was 53.66% bypass, 58.17% prior parallel routing, 59.76% causal serial routing and 52.74% collective solar. Narrow and wide held-centre variants scored 57.80% and 57.13% with higher insertion rates. Two speakers and five SNRs were tested with one matched noise combination. See [protocol and limitations](https://github.com/mbiehl66/SSB-Lab/blob/edda5c2b1eca114abe6bc8099428d13a1fb7f666/experiments/ssb-residual-integration-20261224/README.md). Five regression tests passed after restoring original solar tracking. Browser and radio validation remain outstanding.
