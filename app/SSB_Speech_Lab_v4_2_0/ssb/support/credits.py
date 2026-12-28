"""Accurate installed versions and upstream source provenance."""
from __future__ import annotations
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
import plistlib
import platform
from ssb import config
from ssb.digital import modem_plugin
from ssb.radio.hamlib import HAMLIB
from ssb.support.tools import find_tool

def package_version(name):
    try: return version(name)
    except PackageNotFoundError: return 'not installed'

def app_version(name):
    path=find_tool(name)
    if not path: return 'not installed'
    for part in Path(path).parents:
        if part.suffix=='.app':
            try:
                data=plistlib.loads((part/'Contents/Info.plist').read_bytes())
                return str(data.get('CFBundleShortVersionString') or data.get('CFBundleVersion') or 'version unavailable')
            except Exception: break
    return 'installed; version unavailable'

def credits():
    rows=[]
    def add(name,ver,url,role):
        rows.append(dict(name=name,version=str(ver),url=url,role=role))
    add('Speech Lab',config.APP_VERSION,'https://github.com/mbiehl66/SSB-Lab','Receiver, conventional DSP, interference trackers, fixed gain, time gate, CNN-GRU VAD and integration; application-owned code.')
    add('Python',platform.python_version(),'https://www.python.org/','Runtime.')
    for display,pkg,url,role in [
        ('NumPy','numpy','https://numpy.org/','Numeric arrays and DSP kernels.'),
        ('SciPy','scipy','https://scipy.org/','STFT, resampling, spectra and filtering.'),
        ('SoundFile','soundfile','https://github.com/bastibe/python-soundfile','Audio file I/O.'),
        ('python-sounddevice','sounddevice','https://github.com/spatialaudio/python-sounddevice','Native audio capture and playback.'),
        ('ONNX Runtime','onnxruntime','https://github.com/microsoft/onnxruntime','DeepCW, DPDFNet and application-trained CNN-GRU VAD model inference.'),
        ('wsproto','wsproto','https://github.com/python-hyper/wsproto','MIT; WebSocket connection for live noise suppression.'),
        ('WebRTC VAD wheels','webrtcvad-wheels','https://pypi.org/project/webrtcvad-wheels/','Optional legacy detector.'),
        *([('pySerial','pyserial','https://github.com/pyserial/pyserial','BSD; radio serial port on Windows.')]
          if platform.system()=='Windows' else [])
    ]: add(display,package_version(pkg),url,role)
    from ssb.suppression.neural.dpdf_native import VERSION
    add('DPDFNet',VERSION,'https://github.com/ceva-ip/DPDFNet','Apache-2.0 native-rate streaming port; trained 16 kHz -2/-8 listening models and independent 8 kHz QSO evidence. Continuous FIR rate conversion.')
    try:
        import sounddevice as sd
        add('PortAudio',sd.get_portaudio_version()[1],'https://github.com/PortAudio/portaudio','Native audio library.')
    except Exception: add('PortAudio','version unavailable','https://github.com/PortAudio/portaudio','Native audio library.')
    try:
        import soundfile
        add('libsndfile',soundfile.__libsndfile_version__,'https://github.com/libsndfile/libsndfile','Audio codec library.')
    except Exception: add('libsndfile','version unavailable','https://github.com/libsndfile/libsndfile','Audio codec library.')
    add('DeepCW engine','79104fbe1ea0','https://github.com/e04/deepcw-engine/tree/79104fbe1ea0abd09eb27c6ebf9c6bab364d0d7f','MIT; original wide and narrow ONNX weights, not retrained by us.')
    add('Web Deep CW decoder','f3bea57f7ccb','https://github.com/e04/web-deep-cw-decoder/tree/f3bea57f7ccb2aa817b7810a20bd60bb85087edb','MIT; ported stitching and detection to 48 kHz live single/multi-channel RX.')
    if modem_plugin.available():
        add('pydigi','99646af82ab2','https://github.com/ckoval7/pydigi/tree/99646af82ab2ddb7b274bc731ace64ec792bc883','RTTY/PSK plugin, a separate program under GPL-3.0-or-later; our port disables defective AFC, adds phase-error rejection, continuous resampling, PSK31/63 and experimental QPSK, corrected RTTY character framing, pair/neighbor guards and native TX. Licence, source and notices in plugins/rtty_psk.')
    from ssb.suppression.neural.vad_stream import V12_PATH
    add('Speech Lab CNN-GRU VAD','v7; v12 normalized '+('installed' if V12_PATH.is_file() else 'checkpoint missing'),'https://github.com/mbiehl66/SSB-Lab','Application-developed models; v7 and v12 use ONNX Runtime; v12 uses mandatory causal level normalization, CF gate protection only; default off. Original training checkpoints are archived in the research tree.')
    # Separate programs that this application can connect to. None is included.
    external='Integration with a separate program, not part of Speech Lab. '
    add('fldigi',app_version('fldigi'),'https://sourceforge.net/projects/fldigi/',external+'Digital modem, connected via XML-RPC.')
    add('flrig',app_version('flrig'),'https://sourceforge.net/projects/fldigi/files/flrig/',external+'Radio and PTT control.')
    add('Hamlib',HAMLIB.version() or 'not installed','https://github.com/Hamlib/Hamlib',external+'Radio control via rigctld; installed by the operator.')
    add('BlackHole','version not checked','https://github.com/ExistentialAudio/BlackHole',external+'Optional virtual audio driver.')
    add('RUMlogNG','version not checked','https://dl2rum.de/RUMlogNG/',external+'QSO logging via UDP.')
    return rows
