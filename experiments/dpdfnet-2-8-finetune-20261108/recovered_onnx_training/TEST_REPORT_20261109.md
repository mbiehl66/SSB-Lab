# DPDFNet 8-kHz recovery and pilot training audit (9 November 2026)

## Verified inputs
- Two uploaded stock ONNX models: 2-block model state vector 37,860; 8-block model state vector 57,060.
- Uploaded official CEVA source ZIP at commit `9bd9844a227bb6aa57e55588d8d0e961fcff1c46`.
- Full, independently partitioned corpus: 1,333 training utterances, 32 speakers; 331 validation utterances, 8 disjoint speakers; 2 environmental training recordings and 2 disjoint validation recordings. The 40-case WRR validation set uses those eight validation speakers, never the final test speakers.
- The 8-block stock ONNX file has a mislabeled `profile` metadata value (`dpdfnet2_8khz`); the ONNX recurrent state, network topology and tested numerical parity establish that it is the 8-block architecture.

## Weight reconstruction
- DPDFNet-2: 604 of 611 model state dictionary entries recovered from ONNX tensors. Seven exceptions: five generated deterministic spectral buffers; two auxiliary SNR-head tensors not present in the ONNX enhancement graph.
- DPDFNet-8: 844 of 851 entries recovered. The same seven exceptions.
- Remaining SNR head frozen (does not influence enhancement outputs).
- Recovered PyTorch versus original ONNX (180 real-speech frames): DPDFNet-2 max abs output delta 8.34e-7 in first test / 3.70e-6 in independent package rerun, DPDFNet-8 max delta 1.31e-6 in first test / 8.34e-7 in independent rerun. Recurrent states within ~1.2e-5.

## Actual optimization
- DPDFNet-2: 20 optimizer updates, 32 frames (320 ms) per update; `AdamW`, learning rate 3e-5. Saved full model and optimizer.
- DPDFNet-8: 15 updates, 24 frames (240 ms) per update, otherwise same settings.
- Training mixtures use the original 1,333-utterance training partition with original environmental noise + bandlimited synthetic noises and random SNRs from -15 to +6 dB. No final-test speaker speech used.
- A separate resumed 21st DPDFNet-2 update from the portable package completed successfully in an integration smoke test. This extra test checkpoint is not part of the published 20-update pilot artifact.

## ONNX round-trip after actual training
Trained PyTorch checkpoint -> patched ONNX using original model graph; 180 real-audio frames:
- DPDFNet-2 (step 20): max abs output error 1.36e-7, state error 7.63e-6.
- DPDFNet-8 (step 15): max abs output error 1.07e-6, state error 1.11e-5.
Both below the prespecified numerical parity thresholds of 1e-4 output and 1e-3 state.

## Tests
- Original WRR/cap/data preparation suite: 38 passed.
- Portable recovery/weights/SNR tests: 5 passed.
- Full-corpus manifest member ordering and partition independently checked against the original Opus archives.
- Experimental ONNX audio generation and faster-whisper base.en (beam 2, VAD disabled) executed successfully for one validation speaker / one SNR. This is a **pipeline smoke check only**; neither model has full 40-case validation WRR. The existing user's final held-out clips have not been used for this pilot.

## Decision gate
**Not reached:** requested 1,000 optimizer updates for both architectures; 40-clip weighted WRR model selection and 40-clip independent final WER/WRR confirmation. The short CPU training windows differ substantially from the preceding RNNoise full 20-second BPTT regimen; no generalized intelligibility gain is established. Both source ONNX and continuity-trained model 05 remain untouched.

The portable runner implements the five-SNR primary WRR weights 5/35/35/20/5 and caps 15/15/20/30/30 dB, with +10-dB and -10-dB caps explicitly provisional. It records insertion errors alongside WRR and chooses from complete 40-case validation checkpoints, never by training loss alone.