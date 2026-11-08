# WDSP 2.11 Gaussian SSB WER evaluation

This is an **experimental Linux-only evaluation adapter**, not the full Windows WDSP host. It uses authentic pretrained WDSP 2.11 **Standard (slot 0)** and **Premium (slot 1)** neural weights, converted byte-for-byte from the bundled `nnr_model_{0,1}.c` arrays into `wdsp_nnr_{0,1}.bin` (valid WDSPNN v1 files). The neural interpreter, streaming STFT, tensor reader and model-processing logic remain the WDSP 2.11 originals (`nnet.c`, `nnr.c`, `nnio.c`), except for an unlinked Windows SDR control section excluded from `nnr.c`. Platform compatibility is provided in `linux/comm.h`. `linux/model_stubs.c` disables the built-in weights because the exact files are passed via `SetNNRModelPathSlot`.

Run locally: `python build_port.py`, `gcc -std=c11 -fPIC -O2 -shared -o linux/libwdsp_nnr.so linux/nnr.c linux/nnet.c linux/nnio.c linux/model_stubs.c -l:libfftw3.so.3 -lm`, then `python test_port.py`, then `python run_compare.py`.

Required uploaded experimental assets: `OpenHPSDR-wdsp-master.zip`, `SSB_LibriSpeech_FLAC_part_04.zip`, `dpdfnet2_8khz(1).onnx`, `wisper.zip` (CTranslate2 faster-whisper base.en). Python needs numpy, scipy, soundfile, pandas, faster-whisper, ctranslate2, onnxruntime, dpdfnet; C needs GCC and the FFTW3 runtime. Source GPLv2 or later as set forth in WDSP source headers.

## Comparison
- 3 long LibriSpeech test clips, exactly the same clean speech files and reference transcripts as the earlier Radio RNN benchmark; no re-training.
- Gaussian noise only, 300–3100 Hz Butterworth receiver passband applied once, same underlying noise realization per speaker across SNR values. No conventional noise suppressor or dry/wet blending.
- 8 kHz test input: WDSP upsampled to 16 kHz, processed at its native model rate, then returned to 8 kHz; DPDF retains native 8 kHz inference. Resampling uses `scipy.signal.resample_poly`.
- Standard and Premium tested at default neural parameter values and −20 dB mask floor. No parameter selection on scored test samples.
- 562 sample waveform delay (35.125 ms at 16 kHz) independently established by WDSP native identity-mode audio; WDSP's reported 818-sample block delay includes a 256-sample host callback block. The script removes the waveform displacement.
- Faster-Whisper base.en, 16 kHz ASR input, beam=5, temperature=0, no ASR VAD. Same ASR engine and code for all candidate processing conditions.
- Pooled WER includes substitutions, deletions, insertions. Treat every row as descriptive because only three speakers were evaluated, and all speaker/recording examples have been reused in earlier project research.

## Files
- `build_port.py`: reproducible extraction of WDSP source and native weights; compiler invocation documented above.
- `run_wdsp.py`: original 16 kHz WDSP neural `create_nnr`/`xnnr` streaming inference, delay-adjusted, with slots 0/1.
- `run_compare.py`: paired baseline and WER experiment.
- `test_port.py`: isolated input fidelity, model-loading and matched-noise unit tests.
- `noise_only.py`: separate Gaussian noise-only attenuation diagnostic.
- `results/observations.csv`: full transcriptions, reference words, substitutions/deletions/insertions.
- `results/pooled.csv`: pooled micro WER by model/SNR.

**Do not change the live SSB Speech Lab application based solely on this small experiment.**

## Reproducibility of the independent-seed check

`run_compare.py --variant confirm --snrs 0 --jobs 3` evaluates a newly generated Gaussian noise waveform for each of the same three speakers. The independent-seed results are stored in `results/confirmation_0db.csv`, with separate pooled summary. `decoder_diagnostic.py` evaluates raw speech across five SNRs using beam sizes 1 and 5 while holding every other recognizer parameter constant. It creates `decoder_diagnostic.json`.