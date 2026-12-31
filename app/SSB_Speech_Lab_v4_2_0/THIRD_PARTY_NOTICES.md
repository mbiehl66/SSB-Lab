# Third-party software, source and modifications

Speech Lab's own code is licensed under LICENSE.md. The parts below keep their own licences.

Runtime versions are shown in Credits and software versions (GET /api/credits).
Do not confuse the current upstream release with the version installed locally.

- DeepCW ONNX models: e04/deepcw-engine, commit 79104fbe1ea0abd09eb27c6ebf9c6bab364d0d7f, MIT. https://github.com/e04/deepcw-engine/tree/79104fbe1ea0abd09eb27c6ebf9c6bab364d0d7f
- Streaming stitcher and multi-channel detection port: e04/web-deep-cw-decoder, commit f3bea57f7ccb2aa817b7810a20bd60bb85087edb, MIT. https://github.com/e04/web-deep-cw-decoder/tree/f3bea57f7ccb2aa817b7810a20bd60bb85087edb. We ported the decoder pipeline to 48 kHz audio and per-channel narrow models. Original model weights unmodified. License at ssb/digital/models/deepcw/LICENSE.
- RTTY and PSK plugin (`plugins/rtty_psk/`): a separate program under GPL-3.0-or-later, distributed alongside Speech Lab and run in its own process. It is adapted from ckoval7/pydigi, commit 99646af82ab2ddb7b274bc731ace64ec792bc883, https://github.com/ckoval7/pydigi/tree/99646af82ab2ddb7b274bc731ace64ec792bc883. The port includes corrected AFC handling, streaming resampling, PSK variants, RTTY framing corrections, experimental pair guards and transmitters. Its licence, complete source and notices are in that folder.
- DPDFNet: https://github.com/ceva-ip/DPDFNet and https://pypi.org/project/dpdfnet/. Native-rate streaming code adapted from DPDFNet 0.6.0 (Apache-2.0, license in DPDFNET_LICENSE); external dpdfnet, librosa, Numba and LLVM are not application requirements. No model downloader or offline enhancement API is bundled. Our continuous FIR resampling, input conditioning, wet blend and SSB fine-tune (dpdfnet8_ssb_step1000.onnx) are downstream modifications; the listening models were rebuilt to process several frames per run with unchanged weights; the original models are separately identified.
- Hamlib, fldigi, flrig, BlackHole and RUMlogNG are separate programs that Speech Lab can connect to. They are not part of it and not included. The files in `hamlib/profiles/` are Speech Lab settings, not Hamlib files.
- Python packages are downloaded at first start, not included: NumPy, SciPy, SoundFile and pySerial (BSD), sounddevice, ONNX Runtime and wsproto with h11 (MIT), and optionally webrtcvad-wheels (MIT). Some packages contain further libraries, such as PortAudio (MIT) and libsndfile (LGPL-2.1-or-later); their licences are installed with them.
- Python dependency versions are determined via package metadata; PortAudio and libsndfile versions use their APIs. See requirements-core.txt and requirements-neural.txt.
- v7/v12 CNN-GRU VAD, conventional suppressors and interference filters are application-developed, not credited as third-party model checkpoints. v12 requires the separate research checkpoint and remains off by default.
