# Radio-specific RNNoise training pilot

For results and cautions, see [`REPORT.md`](REPORT.md). Selected network: **95,841 parameters; 32 conditioning channels; 64 GRU units**; selected **epoch 16** by held-out feature-validation loss, not by confirmation WER. The shipped binary is a real, newly-trained RNNoise network (not the original pretrained network), with a 48 kHz native entry point.

The speech and noise archives used for feature generation were supplied separately in the IF Audio Processing project. Recreate the PCM files via `make_training_pcm.py`, compile `dump_features_ssb.c` in `-DTRAINING` mode with the project source and `stub/rnnoise_data.h` included before `src`, then generate 160 training and 32 validation feature sequences using the same seed. To reproduce training:

```bash
python train_ssb.py --epochs 18 --cond 32 --gru 64 --batch 24 --window 200 --lr 0.0015
```

The official source scripts under `rnnoise-main/torch/rnnoise` and `weight-exchange` were used to convert the selected checkpoint to `native_final/rnnoise_data.c` and `.h`. Build the neural inference library by compiling native RNNoise sources against these generated files. Use `evaluate_native.py` to score the compiled model on the pre-reserved 2277/7976 speaker mixtures, with the original Whisper model and exact noise RNG seeds. No conventional noise reduction is used ahead of the neural model.

**Important:** This is an experimental compact **from-scratch** training proof of concept with insufficient data for production; it is not a fully fine-tuned replacement for stock RNNoise. See the report for quantitative limitations and exact confirmation scores.