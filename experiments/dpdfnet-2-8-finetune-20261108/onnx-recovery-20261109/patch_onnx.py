#!/usr/bin/env python3
"""Patch stock streaming ONNX initializers with trained PyTorch streaming state.

Uses only initializers from an already numerically verified ONNX graph; leaves
all nodes and metadata intact. Fuses eval-mode BN, repacks grouped linear,
reorders PyTorch GRU gates to ONNX, and transposes intra-GRU projections.
Does not depend on the onnx Python package; uses wire-format preserving patch.
All patched models MUST be checked by ONNXRuntime against PyTorch.
"""
from pathlib import Path
import argparse,torch,numpy as np,sys,struct
from inspect_proto import fields,unpack_varint
from recover import get_graph,weight_dict

def varint(x):
 buf=bytearray()
 while x>=128:
  buf.append((x&127)|128);x>>=7
 buf.append(x)
 return bytes(buf)

def raw_fields(data):
 i=0
 while i<len(data):
  start=i;tag,i=unpack_varint(data,i);k=tag>>3;wire=tag&7
  if wire==0:_,i=unpack_varint(data,i)
  elif wire==1:i+=8
  elif wire==5:i+=4
  elif wire==2:
   size,i=unpack_varint(data,i);val=data[i:i+size];i+=size
  else:raise ValueError('bad wire '+str(wire))
  yield k,wire,data[start:i],val if wire==2 else None

def encode_len_field(k,content):return varint(k<<3|2)+varint(len(content))+content

def repack_named(p,sd,weights,nodes):
 results={};track=set()
 def put(name,a):
  target=weights[name]
  a=np.asarray(a,dtype=target.dtype)
  if a.shape!=target.shape:raise RuntimeError('Initializer shape mismatch '+name+f'{a.shape}!={target.shape}')
  results[name]=a.copy()
 # named tensor; source may have been lifted to packed groups.
 for name,orig in weights.items():
  if not name.startswith('model.'):continue
  key=name[len('model.'):]
  if key in sd and tuple(sd[key].shape)==orig.shape:
   put(name,sd[key].detach().cpu().numpy());track.add(key)
  elif key.endswith(('.weight','.bias')):
   prefix,kind=key.rsplit('.',1)
   if f'{prefix}.layers.0.{kind}' in sd:
    group=[];i=0
    while f'{prefix}.layers.{i}.{kind}' in sd:
     sk=f'{prefix}.layers.{i}.{kind}'; group.append(sd[sk].detach().cpu().numpy());track.add(sk);i+=1
    if kind=='weight':new=np.stack([g.T for g in group])
    else:new=np.concatenate(group)
    put(name,new)
 # Fold conv and BN exactly as in torch eval mode.
 for node in nodes:
  if node['op']!='Conv' or len(node['input'])<3 or not node['name'].startswith('/model/'):continue
  wname,bname=node['input'][1:3]
  if not wname.startswith('onnx::Conv_'):continue
  prefix=node['name'][len('/model/'):].split('/')
  conv=prefix[0]+'.'+prefix[-2]
  bn_base,idx=conv.rsplit('.',1)
  bn=bn_base+'.'+str(int(idx)+1)
  gamma=sd[bn+'.weight'].numpy();beta=sd[bn+'.bias'].numpy()
  mean=sd[bn+'.running_mean'].numpy();var=sd[bn+'.running_var'].numpy()
  eps=1e-5
  scale=gamma/np.sqrt(var+eps)
  kernel=sd[conv+'.weight'].numpy()*scale.reshape(-1,1,1,1)
  bias=beta-mean*scale
  put(wname,kernel);put(bname,bias)
  track.update([conv+'.weight',bn+'.weight',bn+'.bias',bn+'.running_mean',bn+'.running_var'])
 # Intra-GRU: PyTorch r,z,n -> ONNX z,r,h; same gate permutation is involutive.
 def swap(x):
  n=x.shape[0]//3
  return np.concatenate([x[n:2*n],x[:n],x[2*n:]],axis=0)
 for node in nodes:
  if node['op']=='GRU' and node['name'].startswith('/model/'):
   prefix=node['name'][len('/model/'):].replace('/','.')[:-len('.GRU')]
   W=[];R=[];B=[]
   for suf in ('','_reverse'):
    g=[]
    for k in ('weight_ih','weight_hh','bias_ih','bias_hh'):
     key=f'{prefix}.{k}_l0{suf}'
     g.append(sd[key].numpy());track.add(key)
    W.append(swap(g[0]));R.append(swap(g[1]));B.append(np.r_[swap(g[2]),swap(g[3])])
   for nm,arr in zip(node['input'][1:4],(np.stack(W),np.stack(R),np.stack(B))):put(nm,arr)
  if node['op']=='MatMul' and node['name'].startswith('/model/') and '/fc_intra/' in node['name']:
   key=node['name'][len('/model/'):].replace('/','.')[:-len('.MatMul')]+'.weight'
   put(node['input'][1],sd[key].numpy().T);track.add(key)
 return results,track

def patch_tensor(serialized, replacements):
 tensor_name=None
 for k,wire,raw,content in raw_fields(serialized):
  if k==8:tensor_name=content.decode()
 if tensor_name not in replacements:return serialized,False
 data=replacements[tensor_name].tobytes(order='C')
 out=[];replaced=False
 for k,wire,raw,content in raw_fields(serialized):
  if k==9:
   out.append(encode_len_field(9,data));replaced=True
  else:out.append(raw)
 if not replaced:raise RuntimeError('tensor has no raw_data '+tensor_name)
 return b''.join(out),True

def patch(args):
 ckpt=torch.load(args.checkpoint,map_location='cpu',weights_only=False)
 sd=ckpt['state_dict']
 orig=Path(args.stock).read_bytes()
 weights=weight_dict(args.stock);nodes=get_graph(args.stock)
 patches,track=repack_named(args.stock,sd,weights,nodes)
 print('Tensor replacements',len(patches),'source keys used',len(track))
 model_bytes=[];graph_found=False
 for k,wire,raw,content in raw_fields(orig):
  if k==14 and args.profile:
   old_key=next((bytes(content2).decode() for ek,ew,eraw,content2 in raw_fields(content) if ek==1), None)
   if old_key=='profile':
    nested=[]
    for ek,ew,eraw,content2 in raw_fields(content):
     if ek==2:nested.append(encode_len_field(2,args.profile.encode()))
     else:nested.append(eraw)
    model_bytes.append(encode_len_field(14,b''.join(nested)))
    continue
  if k!=7:
   model_bytes.append(raw);continue
  graph_found=True
  graph_parts=[];count=0
  for gk,gw,graw,gcontent in raw_fields(content):
   if gk==5:
    raw_tensor,changed=patch_tensor(gcontent,patches)
    if changed:count+=1
    graph_parts.append(encode_len_field(5,raw_tensor))
   else:graph_parts.append(graw)
  if count!=len(patches):raise RuntimeError(f'unapplied tensors: {count} vs {len(patches)}')
  model_bytes.append(encode_len_field(7,b''.join(graph_parts)))
 if not graph_found:raise RuntimeError('model graph missing')
 args.output.parent.mkdir(parents=True,exist_ok=True)
 args.output.write_bytes(b''.join(model_bytes))
 print('Wrote',args.output,args.output.stat().st_size,'bytes')

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--stock',type=Path,required=True);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--profile',default=None)
 patch(p.parse_args())