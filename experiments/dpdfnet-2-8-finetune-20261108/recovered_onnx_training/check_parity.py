#!/usr/bin/env python3
"""Cross-check recovered/trained CEVA ONNX streaming outputs with PyTorch."""
import argparse,json,sys
from pathlib import Path
import torch,numpy as np,onnxruntime as ort,soundfile as sf
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'DPDFNet-main'))
from onnx_model.dpdfnet_8khz import DPDFNet8KHz
from onnx_model.infer_dpdfnet_onnx import preprocess_waveform,make_stft_config,load_initial_state_from_metadata
p=argparse.ArgumentParser();p.add_argument('--blocks',type=int,choices=(2,8),required=True);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--onnx',type=Path,required=True);p.add_argument('--wav',type=Path,required=True);p.add_argument('--frames',type=int,default=180);a=p.parse_args()
torch.set_num_threads(1)
source=torch.load(a.checkpoint,map_location='cpu',weights_only=False)
m=DPDFNet8KHz(dprnn_num_blocks=a.blocks);m.load_state_dict(source['state_dict'],strict=True);m.eval();state=m.initial_state()
op=ort.SessionOptions();op.intra_op_num_threads=1;s=ort.InferenceSession(str(a.onnx),sess_options=op,providers=['CPUExecutionProvider'])
meta=s.get_modelmeta().custom_metadata_map
if int(meta['state_size'])!=len(state):raise RuntimeError('Unexpected ONNX recurrent state size')
state_np=load_initial_state_from_metadata(s)
x,sr=sf.read(a.wav,dtype='float32');assert sr==8000
spec=preprocess_waveform(x[:max(8000,80*a.frames)],make_stft_config(160))
diffs=[];sdiffs=[]
with torch.inference_mode():
 for j in range(min(a.frames,spec.shape[1])):
  z=spec[:,j:j+1,:,:].astype('float32')
  out,state=m(torch.from_numpy(z)*float(m.wnorm),state)
  expected,state_np=s.run(None,{'spec':z,'state_in':state_np})
  diffs.append(float(np.max(np.abs(out.numpy()/float(m.wnorm)-expected))))
  sdiffs.append(float(np.max(np.abs(state.numpy()-state_np))))
result={'blocks':a.blocks,'n_frames':len(diffs),'max_output_abs_error':max(diffs),'max_state_abs_error':max(sdiffs),'passed':max(diffs)<1e-4 and max(sdiffs)<1e-3}
print(json.dumps(result,indent=2))
if not result['passed']:raise SystemExit(3)