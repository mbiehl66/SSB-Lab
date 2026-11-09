from pathlib import Path
import struct,collections,sys

def unpack_varint(b,i):
 shift=0;r=0
 while True:
  x=b[i];i+=1;r|=(x&127)<<shift
  if x<128:return r,i
  shift+=7
  if shift>70:raise ValueError('invalid varint')

def fields(b):
 i=0
 while i<len(b):
  tag,i=unpack_varint(b,i);wire=tag&7;number=tag>>3
  if wire==0:
   v,i=unpack_varint(b,i)
  elif wire==1:
   v=b[i:i+8];i+=8
  elif wire==2:
   n,i=unpack_varint(b,i);v=b[i:i+n];i+=n
  elif wire==5:
   v=b[i:i+4];i+=4
  else:raise ValueError(f'unknown {wire}, {i}')
  yield number,wire,v

def tensor_data(path):
 b=memoryview(Path(path).read_bytes())
 graph=next(bytes(v) for k,w,v in fields(b) if k==7)
 counts=collections.Counter()
 for k,w,v in fields(graph):counts[k]+=1
 print('Graph fields',counts)
 tensors=[]
 for k,w,v in fields(graph):
  if k!=5:continue
  d=[];name=None;dtype=None;raw=None;float_data=None
  for tk,tw,tv in fields(v):
   if tk==1:
    if tw==0:d.append(tv)
    else:
     z=0
     while z<len(tv): q,z=unpack_varint(tv,z);d.append(q)
   elif tk==2:dtype=tv
   elif tk==8:name=bytes(tv).decode('utf-8')
   elif tk==9:raw=tv
   elif tk==4:float_data=tv
  tensors.append((name,tuple(d),dtype,len(raw) if raw is not None else None,raw,float_data))
 return tensors

if __name__=='__main__':
 for f in sys.argv[1:]:
  print('\n###',f)
  a=tensor_data(f)
  print('total',len(a),'name_examples')
  for i,(name,shape,typ,length,raw,fd) in enumerate(a[:100]):
   print(i,name,shape,typ,length)
  print('last')
  for i,(name,shape,typ,length,raw,fd) in enumerate(a[-20:]):print(i,name,shape,typ,length)