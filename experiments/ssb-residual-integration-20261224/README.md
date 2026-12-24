# Residual interference integration pilot

This matched offline replay compares the old parallel detector routing with the shared causal furnace → solar → AFN routing. It also tests a separate collective solar candidate and two held-centre variants. The maintained tracker was retained.

## Results

| Variant | Weighted WRR | Weighted insertion rate |
| --- | ---: | ---: |
| No interference filters | 53.66% | 3.17% |
| Previous parallel routing | 58.17% | 4.27% |
| Shared serial routing | 59.76% | 6.10% |
| Collective solar candidate | 52.74% | 4.51% |
| Serial, narrow held-centre variant | 57.80% | 10.67% |
| Serial, wide held-centre variant | 57.13% | 13.41% |

Two utterances from two LibriSpeech speakers, five SNRs (−10, −5, 0, +5, +10 dB), with respective weights 0.10, 0.325, 0.325, 0.20, 0.05. Each condition uses matched furnace and solar recordings plus a synthetic 1373 Hz carrier. Counts are pooled over the two utterances at each SNR. WRR is 100 H/N, insertion rate is 100 I/N. See per-utterance hypotheses and counts, output hashes, per-SNR tables and pause attenuation in results/. This is a small pilot and does not establish generalization or statistical significance.

## Replay

Use Node.js, Python with numpy, scipy, soundfile, faster-whisper 1.2.1 and ctranslate2 4.8.5, and ffmpeg. Supply the project source files and local base.en CTranslate2 model. The input model.bin SHA-256 is 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef. The ASR uses CPU int8, beam 2, no timestamps, a 64-token limit and speech-interval-only scoring. The renderer uses an approximation of Web Audio analyser FFTs, so browser and live-radio results may differ.

Run with a new output directory to avoid reusing rendered audio. The scripts expect the source filenames 06-test-clean.tar.gz, 13-Furnace-Noise-1.mp4 and 15-Solar-noise-2a.mp4.

```bash
python pilot.py --sources /path/project_sources \
  --baseline /path/old/app/SSB_Speech_Lab_v4_2_0 \
  --app /path/new/app/SSB_Speech_Lab_v4_2_0 \
  --model /path/base.en --out /tmp/replay --workers 2 --collective
python acoustic.py --out /tmp/replay
```

Use commit 5963ff46e868fc3aa1e2e66556a3f9580c122e21 for the old checkout and 742af1388540a7d390c75a43233cf25d3f95de5b for the maintained checkout. For the narrow variant use f0b8fa8551a5c3a5acdd509cea06b4dc787086ca as the new checkout. For the wide variant copy solar_held_wide.js over the maintained checkout's ssb/interference/solar_comb.js. Use a separate output directory for each variant. The collective candidate is included alongside the renderer. Results contain hashes of the generated float32 audio, which can be regenerated from the source recordings. The raw source recordings and ASR weights remain in the user's project files.
