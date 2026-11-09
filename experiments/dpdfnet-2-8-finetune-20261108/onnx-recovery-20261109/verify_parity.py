#!/usr/bin/env python3
"""Strict verification: recovered or trained PyTorch streaming audio vs ONNX."""
import argparse,sys,numpy as np,torch,onnxruntime as ort,soundfile as sf,librosa
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/"DPDFNet-main"))
from onnx_model.dpdfnet_8khz import DPDFNet8KHz
from onnx_model.infer_dpdfnet_onnx import make_stft_config,preprocess_waveform

def verify(args):
 torch.set_num_threads(1)
 m=DPDFNet8KHz(dprnn_num_blocks=args.blocks)
 m.load_state_dict(torch.load(args.checkpoint,map_location='cpu',weights_only=False)['state_dict'],strict=True);m.eval()
 opts=ort.SessionOptions();opts.intra_op_num_threads=1
 session=ort.InferenceSession(str(args.onnx),sess_options=opts,providers=['CPUExecutionProvider'])
 meta=session.get_modelmeta().custom_metadata_map
 if args.wav:
  samples,sr=sf.read(args.wav,dtype='float32')
  if sr!=8000:raise ValueError('Expected 8 kHz WAV')
 else:
  rng=np.random.default_rng(18231)
  samples=(.07*np.sin(np.arange(16000)*2*np.pi*670/8000)+.04*rng.standard_normal(16000)).astype(np.float32)
 spec=preprocess_waveform(np.asarray(samples[:16000],np.float32),make_stft_config(160))
 st=m.initial_state();sn=np.zeros(int(meta['state_size']),np.float32)
 a=int(meta['erb_norm_state_size']);b=int(meta['spec_norm_state_size'])
 sn[:a]=np.asarray([float(q) for q in meta['erb_norm_init'].split(',')],np.float32)
 sn[a:a+b]=np.asarray([float(q) for q in meta['spec_norm_init'].split(',')],np.float32)
 diffs=[];sqerr=0;sumref=0
 with torch.no_grad():
  for j in range(min(args.frames,spec.shape[1])):
   x=spec[:,j:j+1]
   y,st=m(torch.from_numpy(x)*float(m.wnorm),st)
   y=y/float(m.wnorm)
   native,sn=session.run(None,{'spec':x,'state_in':sn})
   delta=y.numpy()-native
   diffs.append(float(np.max(np.abs(delta))))
   sqerr+=float(np.square(delta).sum());sumref+=float(np.square(native).sum())
 relative=np.sqrt(sqerr/max(sumref,1e-20)); maxabs=max(diffs)
 print('blocks',args.blocks,'frames',len(diffs),'max_abs',maxabs,'relative_RMSE',relative)
 if maxabs>1e-4 or relative>1e-4:raise SystemExit('PARITY FAILURE')
 return maxabs,relative

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--blocks',type=int,choices=[2,8],required=True)
 p.add_argument('--onnx',type=Path,required=True);p.add_argument('--checkpoint',type=Path,required=True)
 p.add_argument('--wav',type=Path);p.add_argument('--frames',type=int,default=180)
 verify(p.parse_args())