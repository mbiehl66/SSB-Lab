#!/usr/bin/env python3
"""Build an offline, same-sample wet/dry SSB listening player.

Input is the original SSB_Latest_Listening_Tests_20261106.zip.
Audio is converted losslessly from FLAC PCM16 to WAV PCM16 and embedded in
per-case JavaScript for use from an extracted file:// directory.
No filtering, gain normalization, or new neural processing is performed.
"""
import argparse
import base64
import hashlib
import io
import json
import wave
import zipfile
from pathlib import Path
import numpy as np
import soundfile as sf

ap = argparse.ArgumentParser()
ap.add_argument('--source', type=Path, default=Path('SSB_Latest_Listening_Tests_20261106.zip'))
ap.add_argument('--output', type=Path, default=Path('SSB_WetDry_Listening_20261106'))
ap.add_argument('--template', type=Path, default=Path(__file__).with_name('index_template.html'))
opts = ap.parse_args()
out = opts.output
(out / 'packs').mkdir(parents=True, exist_ok=True)

def case_id(speaker, snr):
    return str(speaker) + ('_m' if snr < 0 else '_p') + str(abs(int(snr)))

def to_wav(original):
    with sf.SoundFile(io.BytesIO(original)) as f:
        assert f.samplerate == 16000 and f.channels == 1
        samples = f.read(dtype='int16')
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(16000)
        writer.writeframes(samples.tobytes())
    return stream.getvalue(), samples

audit = []
with zipfile.ZipFile(opts.source) as src:
    cases = json.loads(src.read('listening/manifest.json'))
    for c in cases:
        ident = case_id(c['speaker'], c['snr'])
        encoded = {}
        nframes = None
        pcm_by_method = {}
        for method, path in c['tracks'].items():
            original = src.read('listening/' + path)
            wav, pcm = to_wav(original)
            if nframes is None:
                nframes = len(pcm)
            assert len(pcm) == nframes, (ident, method)
            pcm_by_method[method] = pcm
            encoded[method] = base64.b64encode(wav).decode('ascii')
            audit.append({
                'case': ident, 'method': method, 'frames': len(pcm),
                'sample_rate': 16000,
                'wav_sha256': hashlib.sha256(wav).hexdigest(),
                'original_flac_sha256': hashlib.sha256(original).hexdigest()
            })
        assert 'raw' in encoded
        assert all('direct_' + str(cap) in encoded for cap in (15, 20, 25, 30, 35))
        dry = pcm_by_method['raw'].astype(np.float64)
        wet = pcm_by_method['direct_30'].astype(np.float64)
        for fraction in (0, .25, .5, .70, .9, 1):
            mix = (1 - fraction) * dry + fraction * wet
            assert np.max(np.abs(mix)) <= max(np.max(np.abs(dry)), np.max(np.abs(wet))) + 1e-8
        payload = ('window.SSB_PACKS=window.SSB_PACKS||{};\n' +
                   'window.SSB_PACKS[' + json.dumps(ident) + ']=' +
                   json.dumps(encoded, separators=(',', ':')) + ';\n')
        (out / 'packs' / (ident + '.js')).write_text(payload, encoding='ascii')
        c['id'] = ident
        c['frames'] = nframes
        c['duration_seconds'] = round(nframes / 16000, 6)

(out / 'manifest.json').write_text(json.dumps(cases, indent=2) + '\n')
(out / 'asset_audit.json').write_text(json.dumps({
    'original_package': opts.source.name,
    'case_count': len(cases), 'track_count': len(audit),
    'sample_rate_hz': 16000, 'tracks': audit,
    'mix_equation': 'mix[n]=(1-wet)*original_noisy[n]+wet*enhanced[n]'
}, indent=2) + '\n')
html = opts.template.read_text(encoding='utf-8')
assert html.count('/*METADATA*/') == 1
html = html.replace('/*METADATA*/',
    'window.SSB_CASES=' + json.dumps(cases, separators=(',', ':')) + ';')
(out / 'index.html').write_text(html, encoding='utf-8')
print('Wrote', len(cases), 'cases and', len(audit), 'tracks to', out)
