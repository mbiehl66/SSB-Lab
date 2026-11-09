#!/usr/bin/env python3
"""Speaker-disjoint SSB corpus preparation from the supplied archives.

The manifest is a reproducible source-level partition; never use dev/test speech
for training, and never put the same noise recording in train and validation.
"""
import argparse
import hashlib
import json
import random
import subprocess
import zipfile
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

ARCHIVES = ("SSB_train_opus_part_01.zip", "SSB_train_opus_part_02.zip")
TRAIN_NOISE = ("Solar noise 1a.mp4", "Furnace Noise 1.mp4")
VALID_NOISE = ("Solar noise 2a.mp4", "Furnace noise 2a.mp4")
SR = 8000


def split_speakers(paths, seed=20261107, ntrain=32):
    speakers = sorted({path.split('/')[1] for path in paths})
    if len(speakers) <= ntrain:
        raise ValueError(f"Expected >{ntrain} speakers, found {len(speakers)}")
    random.Random(seed).shuffle(speakers)
    return set(speakers[:ntrain]), set(speakers[ntrain:])


def decode_ffmpeg(source_bytes=None, sr=SR, source_path=None):
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(source_path) if source_path is not None else "pipe:0",
           "-ac", "1", "-ar", str(sr), "-f", "f32le", "pipe:1"]
    proc = subprocess.run(cmd, input=source_bytes if source_path is None else None, capture_output=True, check=False)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[:800])
    return np.frombuffer(proc.stdout, dtype='<f4').copy()


def ssb_bandpass(signal, sr=SR):
    filt = butter(5, (280, 3100), btype="bandpass", fs=sr, output="sos")
    return sosfilt(filt, signal).astype('float32')


def convert_opus_archives(source_root, output, limit=0, seed=20261107):
    indexes = {}
    for filename in ARCHIVES:
        archive = source_root / filename
        if not archive.is_file():
            raise FileNotFoundError(archive)
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                if member.endswith('.opus'):
                    if member in indexes:
                        raise ValueError(f"Duplicate member across archive parts: {member}")
                    indexes[member] = archive
    train, val = split_speakers(indexes, seed)
    ordered = sorted(indexes)
    if limit:
        # Limit only after speaker splitting; select up to limit per split.
        ordered = ([p for p in ordered if p.split('/')[1] in train][:limit] +
                   [p for p in ordered if p.split('/')[1] in val][:limit])
    records = []
    for index, member in enumerate(ordered, start=1):
        speaker = member.split('/')[1]
        split = "train" if speaker in train else "val"
        with zipfile.ZipFile(indexes[member]) as z:
            raw = z.read(member)
        audio = ssb_bandpass(decode_ffmpeg(raw))
        if len(audio) < SR // 3 or not np.isfinite(audio).all():
            continue
        peak = float(np.max(np.abs(audio)))
        if peak > .35:
            audio *= (.35 / peak)
        identifier = Path(member).stem
        relative = f"clean/{split}/{identifier}.npy"
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        np.save(target, audio)
        records.append({"split": split, "speaker": speaker, "source": member,
                        "archive": indexes[member].name, "path": relative,
                        "samples": int(len(audio)), "sha256": hashlib.sha256(raw).hexdigest()})
        if index % 200 == 0:
            print(f"Decoded {index}/{len(ordered)} speech sources", flush=True)
    return records, sorted(train), sorted(val)


def convert_noise(source_root, output):
    records = []
    for split, filenames in (("train", TRAIN_NOISE), ("val", VALID_NOISE)):
        for name in filenames:
            path = source_root / name
            if not path.is_file():
                raise FileNotFoundError(path)
            audio = ssb_bandpass(decode_ffmpeg(source_path=path))
            if not np.isfinite(audio).all() or len(audio) < SR:
                raise ValueError(f"Invalid noise source: {path}")
            rms = float(np.sqrt(np.mean(audio.astype('float64') ** 2)))
            if rms < 1e-6:
                raise ValueError(f"Near-silent noise source: {path}")
            audio /= max(rms, 1e-8)
            relative = f"noise/{split}/{Path(name).stem.replace(' ', '_')}.npy"
            target = output / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            np.save(target, audio)
            records.append({"split": split, "source": name, "path": relative,
                            "samples": int(len(audio)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return records


def build(source_root, output, limit=0, seed=20261107):
    output.mkdir(parents=True, exist_ok=True)
    speech, train_speakers, val_speakers = convert_opus_archives(source_root, output, limit, seed)
    noise = convert_noise(source_root, output)
    manifest = {"schema": "ssb-dpdf-1", "seed": seed, "rate_hz": SR,
                "speech_band_hz": [280, 3100], "train_speakers": train_speakers,
                "val_speakers": val_speakers, "speech": speech, "noise": noise,
                "source_note": "Full Opus training archives; validation speakers and noise disjoint; dev/test clean excluded."}
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps({"speech": len(speech), "train_speakers": len(train_speakers),
                      "val_speakers": len(val_speakers), "noise": len(noise),
                      "manifest": str(output / 'manifest.json')}))
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument('--source-root', type=Path, default=Path('/mnt/data'))
    p.add_argument('--output', type=Path, default=Path('data'))
    p.add_argument('--limit-per-split', type=int, default=0,
                   help='For quick data-preparation smoke test only; 0 means full corpus')
    p.add_argument('--seed', type=int, default=20261107)
    a = p.parse_args()
    build(a.source_root, a.output, a.limit_per_split, a.seed)