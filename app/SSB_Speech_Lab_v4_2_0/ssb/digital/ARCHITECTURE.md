# Digital-mode subsystem layout

The production digital-mode code is split by responsibility.

| Module | Responsibility |
| --- | --- |
| digital.py | Backwards-compatible public imports for callers using the old module |
| modes.py | Mode identifiers, labels, backend availability and mode routing |
| cw_encoder.py | Morse alphabet and CW transmit waveform |
| cw_scan.py | CW tone search and audio device selection |
| deepcw.py | Built-in DeepCW streaming decoder coordinator and legacy import API |
| deepcw_model.py | DeepCW ONNX inference and spectrogram extraction |
| deepcw_ctc.py | CTC posterior blending, decoding, text stitching |
| deepcw_detect.py | Multi-carrier candidate extraction and separation |
| deepcw_tracking.py | Per-carrier tracking and narrow-model transcription |
| deepcw_constants.py | DeepCW inference and tracking parameters |
| psk.py | PSK31/PSK63 mode descriptions (fldigi backend currently) |
| rtty.py | RTTY mode description (fldigi backend currently) |
| fldigi.py | XML-RPC adapter and external RX text |
| external_tools.py | External decoder installation helpers |
| session.py | Capture, stream/file/session lifecycle, decoded text queues |
| transmit.py | CW transmit stream and PTT watchdog |
| qso_log.py | RumLogNG UDP logging |
| routes.py | HTTP-facing digital control API |
| digital_ui.js | Browser digital-mode controls |

**Compatibility:** Existing endpoints, DigitalSession, DeepCwDecoder,
Transmitter, fldigi handling and transmit behaviour retain the same public
names and operational paths. digital.py and deepcw.py re-export
implementation symbols; code should import new concrete modules directly.

**Important:** PSK31/PSK63 and RTTY are currently decoded by external **fldigi**.
Dedicated mode profile files do not imply that native PSK31/BPSK or RTTY
decoders have been implemented. These remain separate feature work.

The frontend also uses a compiled **classic script** so global function
hoisting and existing handler callbacks are unchanged by the source split.
A subsequent step should introduce explicit UI state and dependency injection
rather than relying on shared globals.

Validation from repository root:

    python3 -m compileall -q app/SSB_Speech_Lab_v4_2_0/ssb
    python3 -m unittest discover -s tests -p test_digital_modules.py
    cd app/SSB_Speech_Lab_v4_2_0
    python3 build_frontend.py --check
    python3 build_worklets.py --check

Digital route handlers now consume public `ssb.suppression.cf.service`
recording-selection methods and the `ssb.radio.service` PTT interface,
not private job locks or CI-V ownership globals.
