#!/usr/bin/env python3
"""Checks actual ASR model availability. Optional WAV runs real inference."""
import argparse
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--model',default='base.en')
p.add_argument('--model-dir',type=Path,default=Path(__file__).parent/'models')
p.add_argument('--smoke-wav',type=Path)
a=p.parse_args()
from asr_pipeline import Recognizer
r=Recognizer(a.model_dir,a.model,offline=True)
print(f'OK: model={a.model}, CPU int8, local weights load successfully')
if a.smoke_wav:
    if not a.smoke_wav.exists():raise FileNotFoundError(a.smoke_wav)
    print('ASR transcript:',r(a.smoke_wav))
