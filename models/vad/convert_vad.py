#!/usr/bin/env python3
"""Offline conversion only. Run in a training/conversion environment, never on app launch."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import numpy as np
import torch
from vad_model import CausalCNNGRU

class Probability(torch.nn.Module):
    def __init__(self, net):
        super().__init__(); self.net=net
    def forward(self, features):
        return torch.sigmoid(self.net(features)[:, -1])

def load(path):
    obj=torch.load(path,map_location='cpu',weights_only=True)
    weights=obj.get('state_dict',obj.get('model',obj.get('model_state_dict',obj))) if isinstance(obj,dict) else obj
    net=CausalCNNGRU();net.load_state_dict(weights,strict=True);net.eval()
    return Probability(net).eval()

def convert(source,dest):
    import onnx
    net=load(source)
    torch.onnx.export(net,torch.zeros(1,129,128),str(dest),input_names=['features'],output_names=['probability'],dynamic_axes={'features':{0:'batch',2:'frames'},'probability':{0:'batch'}},opset_version=17,dynamo=False)
    onnx.checker.check_model(str(dest))
    return net

def session(path):
    import onnxruntime as ort
    options=ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1;options.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
    return ort.InferenceSession(str(path),sess_options=options,providers=['CPUExecutionProvider'])

def validate(net,path):
    s=session(path);rng=np.random.default_rng(9301);max_error=0.;count=0
    with torch.inference_mode():
        for batch in (1,2):
            for frames in (1,2,5,16,64,128):
                for scale in (0.,.01,.1,1.,4.):
                    x=(np.abs(rng.standard_normal((batch,129,frames)))*scale).astype(np.float32)
                    expected=net(torch.from_numpy(x)).numpy();actual=s.run(['probability'],{'features':x})[0]
                    np.testing.assert_allclose(actual,expected,atol=2e-5,rtol=2e-5);max_error=max(max_error,float(np.max(np.abs(actual-expected))));count+=batch
    return {'synthetic_probabilities':count,'max_absolute_probability_error':max_error}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('checkpoint',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    torch.set_num_threads(1)
    if a.output.exists():raise FileExistsError(a.output)
    tmp=a.output.with_suffix('.partial.onnx')
    try:
        net=convert(a.checkpoint,tmp);report=validate(net,tmp);tmp.replace(a.output)
    finally:
        tmp.unlink(missing_ok=True)
    report.update(checkpoint_sha256=hashlib.sha256(a.checkpoint.read_bytes()).hexdigest(),onnx_sha256=hashlib.sha256(a.output.read_bytes()).hexdigest())
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
