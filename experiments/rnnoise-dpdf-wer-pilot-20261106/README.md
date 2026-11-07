# SSB RNNoise–DPDFNet-2 WER benchmark (research pilot)

**Measured:** unrestricted DPDFNet-2 vs unprocessed controls, with 536 reference words per 8 noisy conditions plus clean control. **Unmeasured:** genuine RNNoise because its runtime and model were not installed in the offline research container. The RNNoise path is built but verified only with a mock backend.

## Reproduce

1. Put user-provided `SSB_LibriSpeech_FLAC_part_04.zip`, `dpdfnet2_8khz(1).onnx`, `Solar noise 1a.mp4` and the extracted base.en offline Whisper model in accessible directories. The actual clean recordings, solar recording and model weights are not included in this benchmark archive.
2. On a Linux workstation with network access, install `numpy`, `scipy`, `soundfile`, `dpdfnet==0.6.0`, `onnxruntime`, `faster-whisper==1.2.1`, `pyrnnoise==0.4.5`. The project's offline wheelhouse can be used for the non-RNNoise packages, then install authentic `pyrnnoise` from PyPI or a suitable approved wheel. `ffmpeg` is required for solar MP4 decoding.
3. Run `python -m unittest discover -p 'test_benchmark.py' -v`.
4. Run the benchmark:

```bash
python benchmark.py \
  --archive '/path/SSB_LibriSpeech_FLAC_part_04.zip' \
  --dpdf-model '/path/dpdfnet2_8khz(1).onnx' \
  --asr-model '/path/whisper_base_en' \
  --solar-path '/path/Solar noise 1a.mp4' \
  --noise-types gaussian solar \
  --snr-levels -10 -5 0 5 \
  --output results
```

The program outputs `results/per_clip_wer.csv` (full ref/hypothesis, S/D/I), `results/pooled_by_snr.csv` (micro-WER) and `results/conditions.json`. If RNNoise is truly available in the environment, an **additional `engine=rnnoise`** appears. If not, the program states why and will only compute the available engines.

For a faster diagnostic run use one `--clipids test_260_123286_0000` and `--noise-types gaussian --snr-levels -5 0`, but these limited observations are not substitutes for the full experiment.

**Experimental restraint:** do not compare the 2026-11-06 DPDF numerical WER against independent samples scored by a different ASR or noise mixture to claim an RNNoise winner. Run the RNNoise condition against precisely identical waveforms and scoring configuration. Do not make any production preset changes on the basis of this small pilot.

Sources and methodological details: `REPORT.md`.