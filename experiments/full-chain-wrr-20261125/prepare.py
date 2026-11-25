import tarfile,io,json,base64,hashlib,subprocess,zipfile
from pathlib import Path
import soundfile as sf
p=Path('/mnt/data/full_chain_wrr');d=Path('/mnt/data'); rows=[]; meta=[]
exclude={1089,1320,5639,7729,2830,2961,3570,61,121,237,260,6930,2035,2086,2277,1673,2428}
with tarfile.open(d/'test-clean.tar.gz') as t:
 members=t.getmembers(); refs={}
 for m in members:
  if m.name.endswith('.trans.txt'):
   for l in t.extractfile(m).read().decode().splitlines():
    k,v=l.split(' ',1);refs[k]=v
 speakers=set()
 for m in sorted(members,key=lambda m:m.name):
  if not m.name.endswith('.flac'):continue
  uid=Path(m.name).stem; sp=int(uid.split('-')[0]);
  if sp in exclude or sp in speakers or uid not in refs:continue
  b=t.extractfile(m).read();info=sf.info(io.BytesIO(b));dur=info.duration; nw=len(refs[uid].split())
  if not 3.5<=dur<=5.0 or not 8<=nw<=17:continue
  speakers.add(sp); (p/(uid+'.flac')).write_bytes(b);meta.append(dict(id=uid,speaker=sp,text=refs[uid],seconds=dur));
  if len(speakers)==4:break
(p/'speech.json').write_text(json.dumps(meta,indent=2)+'\n')
for label,name in [('furnace','Furnace Noise 1.mp4'),('solar','Solar noise 1a.mp4')]:
 subprocess.run(['ffmpeg','-v','error','-y','-i',str(d/name),'-t','17','-ac','1','-ar','8000','-c:a','flac',str(p/(label+'.flac'))],check=True)
with zipfile.ZipFile(d/'SSB_Speech_Lab_v4_2_0_Complete_Clean.zip') as z:
 (p/'vad_v7_cnn_gru.pt').write_bytes(z.read('SSB_Speech_Lab_v4_2_0/models/vad_v7_cnn_gru.pt'))
for f in sorted(p.iterdir()):
 if f.suffix not in ('.flac','.pt','.json'):continue
 b=f.read_bytes(); s=base64.b64encode(b).decode(); sha=hashlib.sha256(b).hexdigest()
 for off in range(0,len(s),12000):rows.append(dict(name=f.name,offset=off,total=len(s),sha256=sha,data=s[off:off+12000]))
(p/'transfer.txt').write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in rows)+'\n')
print(meta);print('transfer',len(rows),(p/'transfer.txt').stat().st_size)
