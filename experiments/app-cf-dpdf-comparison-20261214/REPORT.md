# Local app CF / trained DPDFNet-2 / trained DPDFNet-8 comparison (2026-12-14)

Status: incomplete. No matched three-arm weighted WRR.

Source: main a93cd2f23e09bbdf8afe0da05f51233efc573c25. Current CF module and live controller reconstructed from the uploaded older app archive plus Git source; verified exact Git blob hashes 926ca70579f3ae9ef40ab85fb52740473c000e21 and 17525362396f3a9524883901b47d9d699cf36396. Rebuilt worklet blob 5e5300363d8cf51f8c4a169b5d1e118e313963fa is not the complete current app bundle. Node AudioWorklet emulation at 48 kHz; default level 3 strength .14444444444444443, 95% wet; blanker, notch, extra bandpass, gate, adaptive wide noise disabled. Delay compensated by 2047 samples. Frozen four-speaker Gaussian seed 0 protocol, verified all source hashes and ASR hashes. Local offline Faster Whisper 1.2.1, CTranslate2 4.8.4, SciPy 1.17.0, NumPy 2.3.5. CPU one thread after initial timeout. New local observation: -10 dB, 121-121726-0003, N=14 S=14 D=0 I=14, WRR 0%, processing 15.455 s for 16.755 s input (includes Node overhead). The run timed out before the next observation. No aggregate reported.

The installed Git connector can read the two binary checkpoints as base64 (10,188,301 and 14,562,555 bytes, respectively) but there is no available transfer into the execution filesystem; direct git clone failed DNS. The only locally uploaded DPDF model is an 8 kHz variant and was not substituted. Current main actually retains ONNX Runtime, as confirmed in dpdf_native.py and the latest commits. No production changes.

Observation:
```json
{"method":"CF L3 95% wet","snr":-10,"case":"121-121726-0003","reference":"HAY FEVER A HEART TROUBLE CAUSED BY FALLING IN LOVE WITH A GRASS WIDOW","hyp":" I'm going to say it's easier.  I'm going to talk to you.  I'm going to talk to you about it.  I'm going to talk to you about it.","source_sha256":"f95b628bf4edd09a8fe1a62d1c0ded81fca69ddfac51b4748e50f690c3432863","mixture_sha256":"e4ad32455244998cedb8d66e1a9fca632c4bc5733a7b1d15b1646d5cb2328841","scored_audio_sha256":"03110517714076ed6d339405fd4430e308852fe13e648b760385fc2b89ec169c","processing_seconds":15.455005078999989,"N":14,"S":14,"D":0,"I":14}
```

Historical comparison branch 20261212 reports CF L3 43.1765% and CF L7 45.3824% weighted WRR on the frozen four-speaker pilot. Trained DPDF-8 56.80% is a separate seven-speaker three-seed study, not matched. No trained DPDF-2 score established in this run. Do not interpret these as a fresh three-arm ranking.
