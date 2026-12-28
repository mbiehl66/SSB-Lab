# SSB Lab

Code repository for the SSB Speech Lab project: a browser-based SSB audio processing application and project-local ASR evaluation tools.

## Download and install SSB Speech Lab

Download **one installer for your operating system**:

| Operating system | Download | Instructions |
|---|---|---|
| macOS (10.15+, Intel/Apple Silicon) | [Download macOS installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Manager.zip?raw=true) | Extract and open Manager.app |
| Linux (glibc, Ubuntu 22.04/24.04 tested) | [Download Linux installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.sh?raw=true) | `sh SSB_Speech_Lab_Installer.sh` |
| Windows (10/11 x64 target; Server CI tested) | [Download Windows installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.ps1?raw=true) | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\SSB_Speech_Lab_Installer.ps1` |

Linux and Windows require no extraction or companion script. Keep the installer for updates; append `run` to launch on Linux or Windows. All installers check runtime compatibility and provision Python when needed. Internet access and repository access are required. Linux and Windows online installs require authenticated GitHub CLI; native OS prerequisites may be needed. Physical USB audio and CAT on Linux/Windows remain untested.

[macOS documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/DISTRIBUTION.md) · [Linux documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/LINUX_INSTALL.md) · [Windows documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/WINDOWS_INSTALL.md)

Do not use Code → Download ZIP for application installation.

## Download and open the research website on macOS

1. Choose **Code → Download ZIP** on this repository page, and extract the ZIP.
2. Open the extracted folder and double-click **`Start_SSB_Website.command`**. The launcher automatically reconstructs the audio/video/screenshot assets from `site/assets-parts/`, starts a loopback-only local HTTP server, and opens the site in your browser.
3. Leave the Terminal window open while using the interactive listening examples; press **Control-C** to stop the server.

Requires Python 3 and the macOS `unzip` utility. If macOS refuses to execute the launcher, open Terminal and run `bash ` followed by dragging `Start_SSB_Website.command` into the Terminal window, then press Return. If you prefer manual commands, first `cd` into the extracted repository root; `cat site/assets-parts/part-*.bin > /tmp/ssb-site-assets.zip; unzip -oq /tmp/ssb-site-assets.zip -d site; python3 -m http.server 8000 --directory site`.

## Repository contents

- `app/SSB_Speech_Lab_v4_2_0/` — current v4.6.02 application source (the directory keeps its v4.2.0 name to preserve links), including the `ssb/` packages, generated worklets, launch scripts, requirements, and the vendored DeepCW CW models. Both VAD ONNX graphs are included; original training checkpoints are archived in `models/vad/` outside the runtime subtree.
- `tools/distribution/` — Manager source, reproducible installer builder, runtime packaging policy and standalone installer download.
- `models/vad/` — original VAD training checkpoints, ONNX exports and validation; never installed as research artifacts.
- `tools/asr-evaluation/` — project-level offline ASR installation, verification, and batch WER evaluation tools.
- `tools/asr-downloader/` — ASR model download and offline bundle preparation scripts.

The current application feature version is v4.6.02; build tags and SOURCE_COMMIT identify exact iterations. Historical v4.5.8 replaced the cw-dit CW wrapper with the DeepCW CNN+CTC engine. The application’s own `README.md` and `PIPELINE.md` document its installation and processing chain, and `TEST_RESULTS_4.5.8.md` documents the DeepCW integration. The ASR evaluation directory has its own usage guide.

## Development workflow

Accepted methods and settings must be captured in GitHub in the same working session. See [project development rules](AGENTS.md) for implementation, validation, commit and reporting requirements.

## Research and experimental results

**[Cross-project research and data index](docs/CROSS_PROJECT_INDEX.md)** — shared entry point for SSB Lab and IC-7300 ChatGPT projects, including exact Git branches, result paths, dataset archives and personal Library locations. Use explicit refs rather than relying on code search.

The `experiments/` directories contain versioned DSP/neural evaluation scripts, tests, documented ASR WER results, and small audit tables for DPDFNet-2, RNNoise, Radio RNN and WDSP. **These are exploratory studies, not changes to the live v4.2.0 processor.** Start with each experiment's `REPORT.md` and `README.md`.

Additional archived results:

- `experiments/compact-soft-mask-20261211/APP_INTEGRATION.md` — v4.6.02 single soft-mask control shaped by the IC-7300 1–15 NR mapping, per-band browser-local state, synthetic checks and live-radio limitations.
- `experiments/furnace-solar-comb-20261115/README.md` — implementation and test evidence for the solar and furnace comb notchers: detection statistics on both furnace recordings, the 8 ms hop-coverage study, live tracker checks, app A/B-gain results, and audio-only MP4 listening excerpts.
- `experiments/rnnoise-real-noise-20261107/REPORT.md` — stock/trained RNNoise and onset variants tested against Gaussian-free uploaded solar/furnace noise, with and without soft receiver band-pass; full report, but the original private run workspace is not bundled.
- `experiments/rnnoise-fresh-gaussian-20261107/RESULTS.md` — a separate two-clip Gaussian holdout summary; full per-clip outputs not available at synchronization.
- `experiments/rnnoise-expanded-qsb-20261108/REPORT.md` — **RETRACTED:** two-second-reset training did not satisfy the required 20-second settling/QSB context. Historical tables must not be used for model selection or training-effect claims.
- `experiments/rnnoise-stateful20-beam2-20261108/REPORT.md` — completed corrected 20-second continuous-state **non-native 8 kHz RNNoise-topology** training, 200-vs-800 passage scaling and QSB ablation. Includes six-speaker beam-2 WER, all-six, per-engine top-error trimmed and strictly paired common-exclusion comparisons. Three trained PyTorch checkpoints and runnable code were delivered as conversation artifacts, not committed binary weights.
- `docs/SSB_Speech_Lab_Handoff_2026-11-07.json` — historical research handoff snapshot; embedded local paths and artifact links are session-specific and not guaranteed to remain accessible.
- `tools/offline-setup/setup_ssb_audio_env.sh` — offline Python 3.12 environment bootstrap; pass an explicit wheel ZIP path if files are stored elsewhere.

## Data and generated files

Small research tables and report outputs are versioned under `experiments/`. Full audio corpora, personal radio recordings, large downloads, virtual environments, and wheel archives are deliberately not committed. Required inference models are versioned in the app subtree; original VAD training checkpoints are versioned separately under models/vad/. Maintain those separately and provide local paths where the experiment scripts require them.

## Licensing and third-party components

Check the license terms for each third-party model, library, dataset, and bundled checkpoint before redistribution. The upstream files supplied for this snapshot did not include a repository-wide license file.

## Current evaluation standard (effective 8 November 2026)

See [`docs/ASR_EVALUATION_PROTOCOL.md`](docs/ASR_EVALUATION_PROTOCOL.md): use **Whisper beam=2** as the default, with **8 held-out clips per SNR/noise/QSB bucket** and a headline pooled WER after dropping the **one highest-WER clip** (7 retained). Preserve all-eight and common-exclusion paired comparisons alongside the trimmed headline; beam=3 is an optional separately labelled sensitivity check.


- `experiments/rnnoise-full384-20261108/BPTT20_CORRECTION.md` — corrected full 20-second backpropagation of the 2.88M-parameter RNNoise-topology network, with matched 5-second comparison, gradient diagnostics and training/provenance constraints. Experimental 8 kHz feature representation; **not** native Xiph RNNoise.
- `experiments/rnnoise-full384-20261108/NOQSB_4SNR_RESULTS_8CLIPS.md` — **completed** 32 no-QSB acoustic clips × seven methods, including +5 dB, 224 matched beam-2 WRR/WER results (104 newly scored), independent equal-step no-QSB legacy/asymmetric checkpoints, all-eight/trimmed/paired checks and per-SNR speaker-bootstrap uncertainty. DPDF remains best on this development corpus; no production change.
- `experiments/rnnoise-full384-20261108/NOQSB_4SNR_PROTOCOL.md` — **current forward-looking evaluation**: primary WRR/secondary WER, −10/−5/0/+5 dB, no QSB, eight clips per bucket, unchanged beam-2/all-eight/own-worst/common-worst checks, no-fade training-arm provenance. Archived QSB results retained.
- `experiments/rnnoise-full384-20261108/ASYMMETRIC_LOSS_PILOT_8CLIPS.md` — controlled 48-step, full-20s-BPTT **asymmetric speech-preservation loss versus unchanged spectral objective**, using identical starting weights/optimizer and matched training. Eight new speaker-disjoint beam-2 development clips per SNR/QSB bucket: no consistent WRR gain; preserve old model and DPDF baseline; no deployment.
- `experiments/rnnoise-full384-20261108/ADAPTIVE_FLOOR_CONFIRMATION_8CLIPS.md` — complete beam-2 eight-new-speaker comparison at −10/−5/0 dB with and without QSB: raw, DPDFNet-2, RNNoise original/fixed/adaptive floors. WRR, WER, all-eight, trimmed, common-exclusion and paired-bootstrap results; source implementation in `experiments/rnnoise-full384-20261108/adaptive_gain_floor.py`. The adaptation helps markedly at 0 dB without QSB but does not generalize across other cells; not deployed.
- `experiments/rnnoise-full384-20261108/GAIN_FLOOR_BAND_DIAGNOSIS.md` — 0 dB beam-2, eight-speaker diagnosis: upper band has substantially lower input SNR, level matching does not recover WRR, and selective lower/global mask floors can recover words without retraining. Includes all-eight and trimmed results, paired sensitivity checks and caveats.
- `experiments/rnnoise-full384-20261108/UNTRAINED_VS_320_WRR_8CLIPS.md` — matching beam-2/eight-speaker WRR and WER comparison of original random-initialized 2.88M model (seed 397) versus 320-update trained full model, raw audio and DPDFNet; documents the 0-dB deterioration after training and includes untrimmed and paired-trim robustness checks.
- `experiments/rnnoise-full384-20261108/MATCHED_BEAM2_WER_8CLIPS.md` — **completed** eight-speaker × six acoustic buckets, beam-2 evaluation of raw audio, DPDFNet-2, and the full RNNoise-topology 5s/245, 20s/245, and 20s/320 checkpoints. Includes 7/8 trimmed, all-eight and common-exclusion WER. The true stock pretrained RNNoise model was **not available** for a matched rerun.

- `experiments/rnnoise-full384-20261108/NOQSB_1920_WRR_TWO_CORPORA.md` — completed matched 1,920-update, two-loss, four-SNR/no-QSB full384 RNNoise study; 800 new mixtures drawn from all 1,333 train-split utterances; WRR/WER on familiar test-clean and **fresh dev-clean eight-speaker** sets, paired bootstrap, all-eight and 7/8 views. **No consistent generalization advantage over DPDFNet**; both full optimizer checkpoints preserved in conversation research artifact; no deployment.
- `experiments/rnnoise-full384-20261108/FRESH_DEV_CLEAN_1520_WRR.md` — additional *new* eight-speaker dev-clean confirmation at −10/−5/0/+5 dB: DPDFNet outperforms both 1,520-update full RNNoise networks in all four no-QSB WRR buckets, with paired uncertainty. Documents the generalization failure despite promising prior test-speaker results.
- `experiments/rnnoise-full384-20261108/INDEPENDENT_1520_WRR_AND_FOURTH_PASS.md` — verified 1,520-update full384 legacy/asymmetric models; 8-speaker, −10/−5/0/+5-dB no-QSB matched WRR/WER, all-eight/trimmed/paired-bootstrap results; documents fourth-pass expansion from 500 to **1,333 training utterances** and 800 new mixtures. Research-only; DPDF deployment unchanged.
