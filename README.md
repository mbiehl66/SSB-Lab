# SSB Lab

Code repository for the SSB Speech Lab project: a browser-based SSB audio processing application and project-local ASR evaluation tools.

## Repository contents

- `app/SSB_Speech_Lab_v4_2_0/` — complete clean v4.2.0 application snapshot, including the worklets, modules, launch scripts, and requirements. The trained VAD checkpoint is not stored in this repository; provide it separately in the documented `models/` location when needed.
- `tools/asr-evaluation/` — project-level offline ASR installation, verification, and batch WER evaluation tools.
- `tools/asr-downloader/` — ASR model download and offline bundle preparation scripts.

The source archives for this snapshot were supplied on 2 November 2026. The application’s own `README.md` and `PIPELINE.md` document its installation and processing chain. The ASR evaluation directory has its own usage guide.

## Data and generated files

Audio corpora, personal radio recordings, transcripts, model checkpoints and downloads, virtual environments, wheel bundles, and experiment outputs are not stored in this repository. Keep them outside the Git working tree and pass local paths through the tools’ manifests. This keeps the repository focused on maintainable source and avoids publishing recordings or large datasets.

## Licensing and third-party components

Check the license terms for each third-party model, library, dataset, and bundled checkpoint before redistribution. The upstream files supplied for this snapshot did not include a repository-wide license file.
