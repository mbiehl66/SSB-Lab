#!/usr/bin/env python3
"""Recover CEVA DPDFNet 8-kHz stream-module tensors from exported ONNX initializer.
Reconstruction requires numerical ONNX/PyTorch parity before downstream training.
"""
from pathlib import Path
import re,sys,struct,collections,json,hashlib
import numpy as np
import torch
from inspect_proto import fields, tensor_data

REPO=str(Path(__file__).resolve().parent / 'DPDFNet-main')
sys.path.insert(0,REPO)
from onnx_model.dpdfnet_8khz import DPDFNet8KHz

def get_graph(path):
    data=memoryview(Path(path).read_bytes())
    graph=next(v for k,w,v in fields(data) if k==7)
    nodes=[]
    for k,w,nb in fields(graph):
        if k!=1:continue
        x={'input':[],'output':[],'name':'','op':''}
        for field,wire,val in fields(nb):
            if field==1:x['input'].append(bytes(val).decode())
            elif field==2:x['output'].append(bytes(val).decode())
            elif field==3:x['name']=bytes(val).decode()
            elif field==4:x['op']=bytes(val).decode()
        nodes.append(x)
    return nodes

def weight_dict(path):
    z=tensor_data(path)
    out={}
    for name,shape,dtype,_,raw,*_ in z:
        if not isinstance(name,str) or raw is None:continue
        types={1:np.float32,7:np.int64,6:np.int32,11:np.float64}
        if dtype not in types:raise RuntimeError(f'Unexpected tensor dtype {name} {dtype}')
        x=np.frombuffer(raw,dtype=types[dtype]); assert x.size==int(np.prod(shape)),(name,shape,x.size)
        out[name]=x.reshape(shape).copy()
    return out

def deexport_gru(x):
    # ONNX GRU gate convention is z, r, h, while nn.GRU state_dict is r, z, n.
    h=x.shape[0]//3
    return np.concatenate([x[h:2*h],x[:h],x[2*h:]],axis=0).copy()

def recover(path, blocks, output):
    torch.set_num_threads(1)
    torch.manual_seed(20261109)
    model=DPDFNet8KHz(dprnn_num_blocks=blocks)
    sd=model.state_dict()
    d=weight_dict(path)
    graph=get_graph(path)
    copied=set();unmapped=[];maps=[]
    def set_one(key,array):
        if key not in sd:raise RuntimeError('unknown '+key)
        x=np.asarray(array)
        if tuple(x.shape)!=tuple(sd[key].shape):raise RuntimeError(f'bad {key} shape {x.shape} != {tuple(sd[key].shape)}')
        if key in copied: raise RuntimeError('duplicate '+key)
        sd[key]=torch.from_numpy(np.ascontiguousarray(x)).to(dtype=sd[key].dtype)
        copied.add(key)
    # Directly serialized weights.
    for name,a in d.items():
        if name.startswith('model.'):
            key=name[len('model.'):]
            if key in sd and sd[key].shape==a.shape:
                set_one(key,a)
    # GroupedLinear weights are grouped batches with (G, in, out), unlike
    # Torch loop variant (G separate .layers.N.weight matrices of (out, in)).
    for name,a in d.items():
        if not name.startswith('model.'):continue
        key=name[len('model.'):]
        if key in sd:continue
        if key.endswith('.weight') or key.endswith('.bias'):
            prefix,kind=key.rsplit('.',1)
            if f'{prefix}.layers.0.{kind}' in sd:
                if kind=='weight':
                    for i in range(a.shape[0]):
                        set_one(f'{prefix}.layers.{i}.weight',a[i].T)
                if kind=='bias':
                    # flattened G*out -> [G,out]
                    groups=0
                    while f'{prefix}.layers.{groups}.bias' in sd: groups+=1
                    for i,part in enumerate(np.asarray(a).reshape(groups,-1)):
                        set_one(f'{prefix}.layers.{i}.bias',part)
    # Fused convolution+batchnorm exporter weights (weights named onnx::Conv_*).
    # The trained convolution is combined into the conv layer; the BatchNorm is
    # an exact affine translation in eval mode (running var = 1 - eps).
    for n in graph:
        if n['op'] != 'Conv' or len(n['input'])<3:continue
        wname,bname=n['input'][1:3]
        if wname not in d or bname not in d or not wname.startswith('onnx::Conv_'):continue
        if not n['name'].startswith('/model/'):continue
        parts=n['name'][len('/model/'):].split('/')
        module=parts[0]+'.'+parts[-2]
        bn_module_name,ci=module.rsplit('.',1)
        bn_key=bn_module_name+'.'+str(int(ci)+1)
        set_one(module+'.weight',d[wname]); bias=d[bname]
        # The original conv output has no bias; place fused bias into BN beta.
        for kind,val in [('weight',np.ones_like(bias)),('bias',bias),('running_mean',np.zeros_like(bias)),('running_var',np.ones_like(bias)* (1.-1e-5))]:
            set_one(f'{bn_key}.{kind}',val)
        k=f'{bn_key}.num_batches_tracked'
        if k in sd:
            set_one(k,np.array(0,dtype=np.int64))
        maps.append((module,bn_key))
    # Convert ONNX-native bidirectional intra-GRU W/R/B back to PyTorch
    # native packed GRU states. GRU's 2 direction bias has [Wb|Rb].
    for n in graph:
        if n['op']!='GRU' or not n['name'].startswith('/model/'):continue
        pref=n['name'][len('/model/'):].replace('/','.')[:-len('.GRU')]
        inps=n['input']; W,R,B=[d[x] for x in inps[1:4]]
        for i,suff in enumerate(('', '_reverse')):
            set_one(f'{pref}.weight_ih_l0{suff}',deexport_gru(W[i]))
            set_one(f'{pref}.weight_hh_l0{suff}',deexport_gru(R[i]))
            h=W.shape[1]
            set_one(f'{pref}.bias_ih_l0{suff}',deexport_gru(B[i,:h]))
            set_one(f'{pref}.bias_hh_l0{suff}',deexport_gru(B[i,h:]))
    # PyTorch linear fc_intra.weight is transpose of exported ONNX MatMul weight.
    for n in graph:
        if n['op']!='MatMul' or not n['name'].startswith('/model/') or '/fc_intra/' not in n['name']:continue
        pref=n['name'][len('/model/'):].replace('/','.')[:-len('.MatMul')]
        w=d[n['input'][1]]
        set_one(pref+'.weight',w.T)
    missing=[k for k in sd if k not in copied]
    # Legal missing keys: deterministic spectral/filter buffers, plus some
    # redundant auxiliary buffers absent from streaming forward.
    print('parameters filled',len(copied),'out of',len(sd),'elements',sum(sd[k].numel() for k in copied),'of',sum(s.numel() for s in sd.values()))
    print('Remaining',len(missing), '\n'+'\n'.join(f'{k}: {tuple(sd[k].shape)}' for k in missing[:90]))
    # Auxiliary local-SNR head was pruned from ONNX and is unused in the audio graph.
    # Initialize deterministically; never imply these two weights were recovered.
    for k in ('enc.lsnr_fc.0.weight', 'enc.lsnr_fc.0.bias'):
        sd[k]=torch.zeros_like(sd[k])
    expected=['erb_fb','erb_inv_fb','stft.w','istft.w_inv','istft_norm.w_inv','enc.lsnr_fc.0.weight','enc.lsnr_fc.0.bias']
    if missing != expected: raise RuntimeError(f'Unexpected missing weights: {missing}')
    # Store for parity testing; don't authorize training if missing parameters.
    model.load_state_dict(sd,strict=True)
    model.eval()
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    torch.save({'state_dict':sd, 'recovered_keys':sorted(copied),'missing':missing,'provenance':{'onnx':str(path),'sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest(), 'blocks':blocks}, 'fused_batchnorms':maps},output)
    return model,missing

if __name__=='__main__':
    b=int(sys.argv[1]);p=sys.argv[2];o=sys.argv[3];recover(p,b,o)