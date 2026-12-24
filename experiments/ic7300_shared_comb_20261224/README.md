# IC-7300 shared comb bank comparison

## Result

Retain the separate furnace and solar paths. The shared bank gave small gains with solar and mixed noise, and lost 1.44 percentage points with furnace noise. All paired speaker bootstrap intervals include zero. These results do not establish equivalence or a consistent improvement.

| Noise | Input weighted WRR | Shared weighted WRR | Separate weighted WRR | Shared minus separate, percentage points | 95% speaker bootstrap interval |
|---|---:|---:|---:|---:|---|
| Furnace | 55.35% | 53.55% | 54.99% | −1.44 | −3.55 to +0.99 |
| Solar | 51.14% | 55.38% | 54.35% | +1.03 | −0.26 to +2.31 |
| Mixed | 50.26% | 51.92% | 51.22% | +0.69 | −1.73 to +3.07 |

## Comparison

The separate path uses the current 48 kHz front-end worklet with furnace, then solar, then the identical spectral/MVDR enhancement worklet. The shared path uses the earlier single-bank worklet, depth-sorted cross-detector deduplication and a 60-notch limit. Both receive the current furnace detector output. Each solar detector sees its own path's intended input, the raw signal for the shared bank and the furnace-stage output for the separate bank. This controlled comparison does not reproduce the older app's original furnace detector.

Both paths use a 250–2950 Hz bandpass, notch strength 0.95, blanker off, gate off, 2048-point standard-latency enhancement, hybrid app dial 8 of 10, and the worklet's 0.95 wet default. The current furnace detector uses its built-in 12 kHz analysis, with a floor of 800 Hz. Solar uses a simulated Web Audio 32768-point Blackman analyser, smoothing 0.55 and 100 ms scans. The replay uses 128-sample blocks. The actual browser timer and message scheduling can differ. This is a 48 kHz app-path test and does not measure the 8 kHz radio implementation or live radio performance.

The current source is [f22066aba38e67241fa11c49c118cb924f717746](https://github.com/mbiehl66/SSB-Lab/commit/f22066aba38e67241fa11c49c118cb924f717746). The legacy front-end snapshot is from [aefbe6f80bf83cbfb28462d2d3892d2422351447](https://github.com/mbiehl66/SSB-Lab/commit/aefbe6f80bf83cbfb28462d2d3892d2422351447), blob 91ba8aca877cd1802a1635fbcf57c3f9725a9269. No application or firmware changes were made.

## Evaluation

Eight distinct LibriSpeech test speakers contributed one scored utterance each, with the original preceding clip audio retained as warmup. The script selects utterances in manifest order, excluding listed previously used speakers, with 4.5–12 s duration, at least 12 words and end time at most 45 s. It scores the selected utterance rather than the full remaining clip. The selected speakers and utterance IDs are in counts.csv.

Each utterance was tested at −10, −5, 0, +5 and +10 dB with furnace, solar and equal-power mixed interference. All three methods share identical input samples for each case. The input baseline is the band-limited mixture. The solar source is a 4.256 s recording repeated with 100 ms crossfades, so results may overstate tracking stability. The furnace and solar recordings each represent a single source file. No independent noise sessions or QSB were tested.

WRR is 100 × correctly aligned reference words / reference words. Insertions are counted in the raw table but do not reduce WRR. Pool word counts over speakers at each SNR, then apply weights 0.10, 0.325, 0.325, 0.20 and 0.05 respectively. Alignment uses the project's lowercase word-token dynamic programming and substitution/deletion/insertion tie order. Faster-Whisper 1.2.1, CTranslate2 4.8.5, CPU int8, beam 2, temperature 0, English, no VAD or previous-text conditioning. Model SHA-256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef.

The intervals use 10,000 paired speaker-cluster resamples with seed 20261224. They describe variation among these eight speakers conditional on these recordings and settings. They do not account for new noise recordings, model error or live listening. There were 120 paired cases, 360 scored outputs, matching input hashes in every case, and different output hashes for the two paths in all 120 cases. The maximum measured input SNR error was below 4 × 10⁻¹⁵ dB.

## Reproduction

Use Python 3.12, Node 24, ffmpeg, NumPy 2.5.4, SciPy 1.18.1, SoundFile 0.14.0 and Faster-Whisper 1.2.1 with CTranslate2 4.8.5. The run used Python 3.12.16, Node 24.24.0 and ffmpeg 7.1.6. The supplied Linux wheels archive contains the evaluation dependencies. The model and source audio remain in the private Library.

From the repository root, with the authorized archives available locally, extract originals and the model, then run:

```bash
unzip -p af_furnace.zip originals/af_furnace.wav > /tmp/bench_furnace.wav
unzip -p Solar_samples_sources.zip sources/solar2.mp4 > /tmp/bench_solar.mp4
mkdir -p /tmp/ssb_model
unzip -o wisper.zip model.bin config.json tokenizer.json vocabulary.txt -d /tmp/ssb_model
python experiments/ic7300_shared_comb_20261224/bench.py \
  --corpus SSB_LibriSpeech_FLAC_part_04.zip \
  --app app/SSB_Speech_Lab_v4_2_0 --model /tmp/ssb_model \
  --out /tmp/bench_results --speakers 8 --workers 6
python experiments/ic7300_shared_comb_20261224/analyze.py /tmp/bench_results
```

Source archive SHA-256 values

| Archive | SHA-256 |
|---|---|
| SSB_LibriSpeech_FLAC_part_04.zip | 1db6231e27816b5dd79cda3e82ed70b2880cfe60e543eeea68e8a83daf81c624 |
| af_furnace.zip | d3f62dafd674c2b1b4e498354688b6a56773e7d4cd8ec87f09db7ffd81704db0 |
| Solar_samples_sources.zip | c1b8f4d2ff804d63f95747e200a7d1b668d0052033050620919abc189c025593 |
| wisper.zip | 59391bd2ecadc4fcfbd96efaf287c56d117ab03b4fb34fa9bba8368f81e5725e |
| SSB_Py312_Linux_Wheels_fixed.zip | 4c4fa417892195a9e0faa2319d7390ee95919e609e881b14b9f844325f8ca4e2 |

The report includes counts.csv with per-case hypotheses, alignments and hashes, anchors.csv with pooled per-SNR scores, summary.csv with weighted scores and paired.json with bootstrap intervals. Audio and model binaries are omitted from Git and remain in the private source archives.
