#!/usr/bin/env python3
"""Extract official-compatible pure state_dict from an SSB fine-tuning checkpoint.

The published streaming exporter expects a state_dict mapping, not the trainer's
full optimizer/history checkpoint. This converter deliberately does not run ONNX
export itself: use the exact upstream exporter with strict validation afterwards.
"""
import argparse
import hashlib
from pathlib import Path
import torch


def extract(src: Path, dst: Path, blocks: int):
    record = torch.load(src, weights_only=True, map_location='cpu')
    if not isinstance(record, dict) or 'state_dict' not in record:
        raise ValueError('Expected trainer checkpoint dictionary with state_dict')
    if record.get('blocks') != blocks:
        raise ValueError(f'Architecture mismatch: expected {blocks}, checkpoint {record.get("blocks")}')
    state = record['state_dict']
    if not isinstance(state, dict) or not state:
        raise ValueError('Checkpoint has no tensors')
    if any(not isinstance(t, torch.Tensor) or not torch.isfinite(t).all().item() for t in state.values()):
        raise ValueError('Nonfinite or non-tensor model weights')
    dst.parent.mkdir(parents=True, exist_ok=True)
    torch.save(state, dst)
    sha = hashlib.sha256(dst.read_bytes()).hexdigest()
    return len(state), sha


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--checkpoint', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--blocks', type=int, required=True, choices=(2, 8))
    a = p.parse_args()
    n, digest = extract(a.checkpoint, a.output, a.blocks)
    print(f'Exported {n} tensors to {a.output}, sha256={digest}')


if __name__ == '__main__':
    main()