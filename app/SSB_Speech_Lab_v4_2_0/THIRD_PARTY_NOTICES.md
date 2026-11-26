# Third-party software, source and modifications

Runtime versions are shown in Credits and software versions (GET /api/credits).
Do not confuse the current upstream release with the version installed locally.

- DeepCW ONNX models: e04/deepcw-engine, commit 79104fbe1ea0abd09eb27c6ebf9c6bab364d0d7f, MIT. https://github.com/e04/deepcw-engine/tree/79104fbe1ea0abd09eb27c6ebf9c6bab364d0d7f
- Streaming stitcher and multi-channel detection port: e04/web-deep-cw-decoder, commit f3bea57f7ccb2aa817b7810a20bd60bb85087edb, MIT. https://github.com/e04/web-deep-cw-decoder/tree/f3bea57f7ccb2aa817b7810a20bd60bb85087edb. We ported the decoder pipeline to 48 kHz audio and per-channel narrow models. Original model weights unmodified. License at ssb/digital/models/deepcw/LICENSE.
- pydigi: ckoval7/pydigi, commit 99646af82ab2ddb7b274bc731ace64ec792bc883, GPL-3.0-or-later. https://github.com/ckoval7/pydigi/tree/99646af82ab2ddb7b274bc731ace64ec792bc883. Our port includes corrected AFC handling, streaming resampling, PSK variants, RTTY framing corrections, experimental pair guards and native transmitters. See pydigi_vendor/LICENSE and accompanying notes. Preserve GPL source availability and notices if distributing a derivative work; this file is not a license grant for Speech Lab's original code.
- DPDFNet: https://github.com/ceva-ip/DPDFNet and https://pypi.org/project/dpdfnet/. Runtime dependency dpdfnet>=0.6.0,<0.7. Our continuous FIR resampling, input conditioning, wet blend and SSB fine-tune (dpdfnet8_ssb_step1000.onnx) are downstream modifications; the original models are separately identified.
- Hamlib 4.7.2: https://github.com/Hamlib/Hamlib/tree/4.7.2. Bundled Darwin arm64 rigctl/rigctld and libraries, load-command relocation and ad-hoc signatures; other hosts may have a different installed version. hamlib/bin/licenses/ retains upstream license notices, including libusb (https://github.com/libusb/libusb).
- External fldigi, flrig, BlackHole and RUMlogNG are not bundled. Version claims limited to locally detectable values.
- Python dependency versions are determined via package metadata; PortAudio and libsndfile versions use their APIs. See requirements-core.txt and requirements-neural.txt.
- v7/v12 CNN-GRU VAD, conventional suppressors and interference filters are application-developed, not credited as third-party model checkpoints. v12 requires the separate research checkpoint and remains off by default.
