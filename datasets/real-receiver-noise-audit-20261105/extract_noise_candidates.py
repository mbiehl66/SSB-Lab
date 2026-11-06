#!/usr/bin/env python3
"""Regenerate short receiver-noise audit candidates from user-supplied MP3 in ZIP.

Candidates are NOT certified speech-free. Human listening approval is required.
Requires numpy, soundfile and ffmpeg on PATH. Does not change gain or filtering.
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source-zip', required=True, type=Path)
    ap.add_argument('--manifest', type=Path, default=Path(__file__).with_name('manifest.json'))
    ap.add_argument('--out', type=Path, default=Path('rebuilt_receiver_noise'))
    args = ap.parse_args()
    manifest = json.loads(args.manifest.read_text())
    with zipfile.ZipFile(args.source_zip) as archive:
        source = archive.read(manifest['source_file'])
    if hashlib.sha256(source).hexdigest() != manifest['source_sha256']:
        raise ValueError('Source MP3 SHA-256 differs: refusing to use another recording')
    with tempfile.TemporaryDirectory() as tmp:
        mp3 = Path(tmp) / 'source.mp3'
        mp3.write_bytes(source)
        decoded = subprocess.run(
            ['ffmpeg', '-nostdin', '-v', 'error', '-i', str(mp3),
             '-ar', '8000', '-f', 'f32le', '-acodec', 'pcm_f32le', '-'],
            stdout=subprocess.PIPE, check=True)
    audio = np.frombuffer(decoded.stdout, dtype='<f4').reshape(-1, 2)
    (args.out / 'clips').mkdir(parents=True, exist_ok=True)
    for clip in manifest['candidates']:
        start, end = int(clip['start_s']), int(clip['end_s'])
        ch = 0 if clip['channel'] == 'left' else 1
        segment = audio[start*8000:end*8000, ch]
        if len(segment) != (end-start)*8000:
            raise ValueError('Truncated source')
        dest = args.out / clip['audio_file']
        sf.write(dest, segment, 8000, subtype='PCM_16', format='FLAC')
        if hashlib.sha256(dest.read_bytes()).hexdigest() != clip['sha256_flac']:
            raise ValueError(f'Audio content mismatch: {clip["id"]}')
        print('OK:', clip['id'])

if __name__ == '__main__':
    main()
