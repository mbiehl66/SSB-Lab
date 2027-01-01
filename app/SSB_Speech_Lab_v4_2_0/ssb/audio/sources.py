"""Recordings and uploads that feed the offline processing job.

Selection state (which take is loaded, what the last job produced) belongs to
the conventional-suppression job; this module owns capture into files, format
conversion, spectrum/source serving and the audio-device scan.
"""
from __future__ import annotations

import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, unquote

import numpy as np

from ssb import config
from ssb.audio.recorder import Recorder
from ssb.radio.ic7300.if_auto import demodulate_if_48k_to_16k, identify_wav
from ssb.suppression.cf.job import JOB
from ssb.support.router import ROUTER

RECORDER = Recorder()


def convert_upload(raw_path: Path, stamp: str, name: str):
    """Decode an uploaded take to 48 kHz, then to 16 kHz AF or demodulated IF.

    Returns ``(converted, info, detection)``; raises with a user-facing message.
    """
    import soundfile as sf
    converted = config.UPLOAD_DIR / (stamp + Path(name).stem + '.wav')
    if converted == raw_path:
        converted = config.UPLOAD_DIR / (stamp + Path(name).stem + '_decoded.wav')
    exe = shutil.which('ffmpeg')
    if not exe:
        raise RuntimeError('FFmpeg is missing. Install it with: brew install ffmpeg')
    # Preserve IF above 8 kHz by decoding to 48 kHz FIRST.
    # Using the first channel avoids phase cancellation if a stereo audio
    # capture duplicated/delayed the IF on ch 2.
    temp48 = config.UPLOAD_DIR / (stamp + Path(name).stem + '_48k_unclassified.wav')
    try:
        cmd = [exe, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
               '-i', str(raw_path), '-map', '0:a:0', '-vn',
               '-af', 'pan=mono|c0=c0', '-ar', '48000',
               '-c:a', 'pcm_s24le', str(temp48)]
        completed = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   timeout=180, check=False)
        if completed.returncode != 0:
            detail = completed.stderr.decode('utf-8', errors='replace').strip()
            raise ValueError('Cannot decode this audio file: ' + (detail[-360:] or 'FFmpeg failed'))
        detection = identify_wav(temp48)
        if detection['mode'] == 'if':
            demodulate_if_48k_to_16k(temp48, converted, config.if_carrier())
        else:
            # Audio files must be 16 kHz for the offline DSP.
            cmd = [exe, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                   '-i', str(temp48), '-ar', '16000', '-c:a', 'pcm_s16le', str(converted)]
            completed = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       timeout=180, check=False)
            if completed.returncode != 0:
                raise ValueError('Cannot resample AF recording')
    finally:
        temp48.unlink(missing_ok=True)
    info = sf.info(str(converted))
    if info.channels != 1 or info.frames < 8000:
        raise ValueError('Audio file too short or invalid (minimum 0.5 seconds).')
    if info.duration > 3600:
        raise ValueError('Recording is too long (limit 60 minutes).')
    return converted, info, detection


def convert_capture(raw_path: Path):
    """Keep the 48 kHz capture, produce the 16 kHz AF variant for processing."""
    import soundfile as sf
    info = sf.info(str(raw_path))
    if info.samplerate != 48000:
        raise ValueError('Recording rate must be 48 kHz for automatic IF detection; original capture preserved')
    detection = identify_wav(raw_path)
    converted = raw_path.with_name(raw_path.stem + '_AF.wav')
    if detection['mode'] == 'if':
        demodulate_if_48k_to_16k(raw_path, converted, config.if_carrier())
    else:
        exe = shutil.which('ffmpeg')
        if not exe:
            raise RuntimeError('Install ffmpeg for AF recording conversion')
        completed = subprocess.run([exe, '-nostdin', '-v', 'error', '-y',
                                    '-i', str(raw_path), '-ar', '16000', '-ac', '1',
                                    '-c:a', 'pcm_s16le', str(converted)],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   timeout=180, check=False)
        if completed.returncode:
            raise ValueError('AF recording resampling failed')
    return converted, detection


@ROUTER.get('/api/spectrum')
def spectrum(self, u):
    from scipy import signal as scipy_signal
    import soundfile as sf
    with JOB.lock:
        path = JOB.selected
    if path is None or not path.is_file():
        raise FileNotFoundError('Load a recording first')
    with sf.SoundFile(str(path)) as sfh:
        fs = sfh.samplerate
        # Compute spectra of spaced windows throughout the recording,
        # rather than loading the full hour-long file into memory.
        n = min(12, max(1, int(len(sfh) // (fs * 5))))
        segments = []
        for pos in np.linspace(0, max(0, len(sfh) - fs * 2), n).astype(int):
            sfh.seek(int(pos))
            a = sfh.read(frames=min(fs * 2, len(sfh) - int(pos)), dtype='float32', always_2d=True).mean(axis=1)
            if a.size >= 1024:
                segments.append(a)
    if not segments:
        raise ValueError('Recording too short for spectrum')
    powers = []
    for a in segments:
        freq, v = scipy_signal.welch(a, fs=fs, nperseg=min(4096, len(a)))
        powers.append(np.interp(np.linspace(0, 4000, 401), freq, v, left=v[0], right=0))
    # Convert Welch's one-sided Hann PSD (power/Hz) to the sinusoidal
    # amplitude represented by each FFT bin. A 0.1-full-scale sine at a bin
    # centre is about -20 dBFS, making the fixed chart scale meaningful for
    # recorded audio.
    fft_n = min(4096, min(map(len, segments)))
    db = 10 * np.log10(np.maximum(np.mean(powers, axis=0) * 3.0 * fs / fft_n, 1e-15))
    return self._respond_json({'freq_hz': list(range(0, 4001, 10)),
                               'db': np.round(db, 1).tolist(),
                               'kind': 'averaged input amplitude (approximate dBFS)'})


@ROUTER.get('/api/source')
def source(self, u):
    with JOB.lock:
        path = JOB.selected
    if path is None or not path.is_file():
        raise FileNotFoundError('Load a recording first')
    return self._send_audio(path)


@ROUTER.get('/api/audio')
def processed_track(self, u):
    name = parse_qs(u.query).get('file', [''])[0]
    with JOB.lock:
        if JOB.result is None or name not in [x['file'] for x in JOB.result.get('tracks', [])]:
            raise FileNotFoundError('Track is unavailable')
        p = JOB.output_dir / name
    return self._send_audio(p)


@ROUTER.get('/api/devices')
def devices(self, u):
    force = 'refresh=1' in (u.query or '')
    return self._respond_json({'devices': RECORDER.devices(force)})


@ROUTER.post('/api/upload')
def upload(self, u):
    with JOB.lock:
        if JOB.busy or RECORDER.status()['active']:
            raise RuntimeError('Stop the current job before selecting another recording')
    name = unquote(parse_qs(u.query).get('name', ['recording.wav'])[0])
    name = Path(name.replace('\\', '/')).name
    # Accept common compressed formats; decode with FFmpeg to a stable
    # 16 kHz, 16-bit mono WAV for the signal-processing engine.
    allowed = ('.wav', '.flac', '.ogg', '.aiff', '.aif', '.mp3',
               '.m4a', '.aac', '.opus', '.wma', '.mp4', '.m4v')
    if not name.lower().endswith(allowed):
        raise ValueError('Unsupported file type. Choose MP3, WAV, FLAC, OGG, AIFF, M4A, MP4, AAC, Opus or WMA.')
    length = int(self.headers.get('Content-Length', '0'))
    if not 0 < length <= 350_000_000:
        raise ValueError('File must be smaller than 350 MB.')
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f_')
    raw_path = config.UPLOAD_DIR / (stamp + name)
    converted = None
    try:
        with raw_path.open('wb') as f:
            remain = length
            while remain:
                buf = self.rfile.read(min(remain, 1024 * 1024))
                if not buf:
                    raise IOError('Incomplete file upload')
                f.write(buf)
                remain -= len(buf)
        converted, info, detection = convert_upload(raw_path, stamp, name)
    except Exception:
        if converted is not None:
            converted.unlink(missing_ok=True)
        raw_path.unlink(missing_ok=True)
        raise
    with JOB.lock:
        JOB.selected = converted
        JOB.result = None
        JOB.error = ''
    return self._respond_json({'selected': str(converted),
                               'source_name': name, 'duration': round(info.duration, 1),
                               'converted': name.lower().endswith(('.mp3', '.m4a', '.aac', '.opus', '.wma')),
                               'input_type': detection['mode'].upper(),
                               'input_uncertain': detection['uncertain'],
                               'input_band_ratio_db': detection['confidence_db']})


@ROUTER.post('/api/record/start')
def record_start(self, u):
    o = self._read_json()
    with JOB.lock:
        if JOB.busy:
            raise RuntimeError('Wait until processing completes')
    dev = o.get('device')
    if dev in (None, ''):
        raise ValueError('No capture device selected. Scan devices and choose the radio input.')
    device = int(dev)
    filepath = config.CAPTURE_DIR / (datetime.now().strftime('LiveAudio_%Y-%m-%d_%H-%M-%S') + '.wav')
    path = RECORDER.start(device, filepath)
    return self._respond_json({'file': path})


@ROUTER.post('/api/record/stop')
def record_stop(self, u):
    result = RECORDER.stop()
    raw_path = Path(result['file'])
    # Retain the original capture on disk for reproducibility;
    # feed the converted AF variant to the DSP/file preview.
    converted, detection = convert_capture(raw_path)
    with JOB.lock:
        JOB.selected = converted
        JOB.result = None
        JOB.error = ''
    result.update({'file': str(converted), 'raw_file': str(raw_path),
                   'input_type': detection['mode'].upper(),
                   'input_uncertain': detection['uncertain']})
    return self._respond_json(result)
