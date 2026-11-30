"""Neural suppression: streaming backends, browser worklet, VAD.

    neural_suppression.js   browser packet/alignment/blend stage
    neural_controller.js    registers the neural AudioWorklet
    neural_stream.py        DPDFNet / RNNoise stateful 48 kHz backends
    vad_stream.py, vad_inference.py, speech_vad.py  voice-activity detection
    radio_rnnoise.py        optional user-supplied radio-trained RNNoise
    sessions.py             live session registry
"""
