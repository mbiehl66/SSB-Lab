#!/usr/bin/env python3
"""Download and verify the exact CTranslate2 Whisper base.en model used earlier."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "model_manifest.json").read_text(encoding="utf-8"))


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_model(folder):
    failures = []
    for filename, expected in MANIFEST["sha256"].items():
        p = folder / filename
        if not p.is_file():
            failures.append(f"MISSING {filename}")
            continue
        observed = file_hash(p)
        if observed != expected:
            failures.append(f"MISMATCH {filename}: observed {observed}; expected {expected}")
        else:
            print(f"OK {filename}: {observed}")
    return failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path, default=HERE / "asr_model")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    output = args.dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if not args.verify_only:
        from huggingface_hub import snapshot_download
        print(f"Downloading {MANIFEST['repository']} revision {MANIFEST['revision']} -> {output}")
        snapshot_download(
            repo_id=MANIFEST["repository"],
            revision=MANIFEST["revision"],
            local_dir=str(output),
            allow_patterns=list(MANIFEST["sha256"].keys()),
        )
    failures = verify_model(output)
    if failures:
        raise SystemExit("Model verification failed:\n" + "\n".join(failures))
    print("Model matches all four files in the historical evaluation manifest.")


if __name__ == "__main__":
    main()
