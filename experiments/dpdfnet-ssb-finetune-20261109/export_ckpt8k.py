#!/usr/bin/env python3
"""Export a fine-tuned 8 kHz streaming checkpoint to ONNX (raw streaming keys).
Usage: export_ckpt8k.py <checkpoint.pth> <output.onnx>"""
import sys, torch
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'vendor/DPDFNet'))
from onnx_model.dpdfnet_8khz import DPDFNet8KHz
from onnx_model.layers import convert_grouped_linear_to_einsum
from onnx_model.export_dpdfnet_8khz_to_onnx import export_onnx, build_meta_data, add_meta_data

ckpt, out = sys.argv[1], Path(sys.argv[2])
m = DPDFNet8KHz(dprnn_num_blocks=8)
sd = torch.load(ckpt, map_location='cpu', weights_only=True)
m.load_state_dict(sd, strict=True)
convert_grouped_linear_to_einsum(m)
m.eval()
out.parent.mkdir(parents=True, exist_ok=True)
export_onnx(m, out, opset=17, use_dynamic_axes=False, exporter='legacy')
add_meta_data(out, build_meta_data(m, 'dpdfnet8_8khz'))
print('exported', out)
