"""Accurate installed versions and upstream source provenance."""
from __future__ import annotations
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
import plistlib
import platform
from ssb import config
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
        ('WebRTC VAD wheels','webrtcvad-wheels','https://pypi.org/project/webrtcvad-wheels/','Optional legacy detector.')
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
    if (config.APP_DIR/'pydigi_vendor/LICENSE').is_file():
        add('pydigi','99646af82ab2','https://github.com/ckoval7/pydigi/tree/99646af82ab2ddb7b274bc731ace64ec792bc883','GPL-3.0-or-later; our port disables defective AFC, adds phase-error rejection, continuous resampling, PSK31/63 and experimental QPSK, corrected RTTY character framing, pair/neighbor guards and native TX. Upstream and local notices in pydigi_vendor.')
    from ssb.suppression.neural.vad_stream import V12_PATH
    add('Speech Lab CNN-GRU VAD','v7; v12 normalized '+('installed' if V12_PATH.is_file() else 'checkpoint missing'),'https://github.com/mbiehl66/SSB-Lab','Application-developed models; v7 and v12 use ONNX Runtime; v12 uses mandatory causal level normalization, CF gate protection only; default off. Original training checkpoints are archived in the research tree.')
    add('fldigi',app_version('fldigi'),'https://sourceforge.net/projects/fldigi/','External modem; XML-RPC follows operator-selected modem. Also algorithmic reference for PSK AFC.')
    add('flrig',app_version('flrig'),'https://sourceforge.net/projects/fldigi/files/flrig/','External radio and PTT control.')
    add('Hamlib','4.7.2 (bundled macOS arm64)','https://github.com/Hamlib/Hamlib/tree/4.7.2','Bundled rigctl/rigctld; relocated library load paths, ad-hoc signed; local radio profiles. Other platforms may use system installation.')
    add('libusb','bundled library; exact version not recorded','https://github.com/libusb/libusb','Hamlib dependency; upstream LGPL notice retained.')
    add('BlackHole','driver version not queried','https://github.com/ExistentialAudio/BlackHole','Optional external virtual audio driver; not distributed with Speech Lab.')
    add('RUMlogNG','external version not queried','https://dl2rum.de/RUMlogNG/','QSO logging via UDP; not bundled.')
    return rows
