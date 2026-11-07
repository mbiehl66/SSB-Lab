#!/usr/bin/env python3
"""Extract only the authentic native RNNoise library from the supplied pyrnnoise 0.4.5 wheel.

Usage: python install_native.py /path/to/pyrnnoise-0.4.5-py3-none-manylinux1_x86_64.whl
"""
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
import argparse
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('wheel',type=Path)
a=p.parse_args()
with ZipFile(a.wheel) as z:
    matches=[n for n in z.namelist() if n.endswith('/pyrnnoise/librnnoise.so')]
    if len(matches)!=1:raise RuntimeError(f'Expected exactly one native library in wheel: {matches}')
    content=z.read(matches[0])
out=Path(__file__).resolve().parent/'native'/'librnnoise.so'
out.parent.mkdir(parents=True,exist_ok=True)
out.write_bytes(content)
print(f'Extracted genuine RNNoise C library to {out} (sha256={sha256(content).hexdigest()})')