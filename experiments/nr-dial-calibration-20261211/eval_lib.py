"""Fixed SSB evaluation cases and reusable content-addressed ASR cache."""
import csv, glob, hashlib, io, json, re, zipfile
from pathlib import Path
import numpy as np
import scipy.signal as sig
import soundfile as sf
FS=8000
SNR_LIST=[15,10,5,0,-5,-10]
SOS=sig.butter(6,[300,3100],fs=FS,btype='bandpass',output='sos')
def bandpass(x): return sig.sosfilt(SOS,x).astype(np.float32)
def digest(x): return hashlib.sha256(x).hexdigest()
def words(s): return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)*",s.lower().replace('’',"'"))
def counts(ref,hyp):
    a,b=words(ref),words(hyp); prev=[(j,0,0,j) for j in range(len(b)+1)]
    for i,x in enumerate(a,1):
        row=[(i,0,i,0)]
        for j,y in enumerate(b,1):
            t=prev[j-1]; s=(t[0]+(x!=y),t[1]+(x!=y),t[2],t[3]); t=prev[j]; d=(t[0]+1,t[1],t[2]+1,t[3]); t=row[-1]; ins=(t[0]+1,t[1],t[2],t[3]+1); row.append(min((s,d,ins),key=lambda v:v[0]))
        prev=row
    _,s,d,i=prev[-1]; return dict(N=len(a),S=s,D=d,I=i)
def build_cases(data_root,split='test',n_speakers=4):
    paths=sorted(glob.glob(str(Path(data_root)/'SSB_LibriSpeech_FLAC_part_*.zip'))); records={}; boundaries={}
    for p in paths:
        with zipfile.ZipFile(p) as z:
            for n in z.namelist():
                if n.endswith('utterance_boundaries.csv'):
                    for r in csv.DictReader(io.StringIO(z.read(n).decode())): boundaries.setdefault(r['clip_id'],[]).append(r)
                elif '/'+split+'/' in n and n.endswith('.flac'): records[Path(n).stem]=(p,n)
    seen=set(); cases=[]
    for clip,(p,n) in sorted(records.items()):
        speaker=clip.split('_')[1]
        if speaker in seen: continue
        cand=[r for r in boundaries.get(clip,[]) if r['scored']=='1' and 5<=float(r['end_s'])-float(r['start_s'])<=12 and len(words(r['reference_text']))>=12]
        if not cand: continue
        r=sorted(cand,key=lambda x:float(x['start_s']))[0]; a,b=round(float(r['start_s'])*FS),round(float(r['end_s'])*FS)
        with zipfile.ZipFile(p) as z: raw=z.read(n)
        x,sr=sf.read(io.BytesIO(raw),dtype='float32'); x=bandpass(sig.resample_poly(x,FS,int(sr))); x=x[max(0,a-10*FS):b]; offset=min(a,10*FS)
        x=x/(np.sqrt(np.mean(x[offset:]**2))+1e-8)*.08
        cases.append(dict(id=r['utterance_id'],speaker=speaker,clip=clip,ref=r['reference_text'],offset=offset,source_sha256=digest(raw),clean=x.astype(np.float32)));seen.add(speaker)
        if len(cases)==n_speakers:break
    return cases
def mixture(case,snr,seed=0):
    x=case['clean']; o=case['offset']; seed_int=int(digest(f"{case['id']}:{seed}".encode())[:16],16); n=bandpass(np.random.default_rng(seed_int).standard_normal(len(x)));n*=np.sqrt(np.mean(x[o:]**2)/(np.mean(n[o:]**2)+1e-20))*10**(-snr/20);return x,n
class Cache:
    def __init__(self,path,asr_id,transcribe):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.asr_id=asr_id;self.transcribe=transcribe;self.rows={}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                r=json.loads(line); self.rows[r['key']]=r
    def score(self,audio,reference):
        audio=np.ascontiguousarray(audio,dtype='<f4'); key=digest(audio.tobytes()+json.dumps([self.asr_id,reference,'word-regex-v1'],sort_keys=True).encode())
        if key not in self.rows:
            hyp=self.transcribe(audio);r=dict(key=key,hyp=hyp,**counts(reference,hyp)); self.rows[key]=r
            with self.path.open('a') as f:f.write(json.dumps(r)+'\n')
        return self.rows[key]
def pooled(rows):
    out=[]
    for m,snr in sorted(set((r['method'],r['snr']) for r in rows)):
        rs=[r for r in rows if r['method']==m and r['snr']==snr]; n,s,d,i=[sum(r[k] for r in rs) for k in ['N','S','D','I']];out.append(dict(method=m,snr=snr,clips=len(rs),N=n,S=s,D=d,I=i,WRR=100*(n-s-d)/n,WER=100*(s+d+i)/n,noise_att_db=float(np.mean([r['noise_att_db'] for r in rs])),speech_att_db=float(np.mean([r['speech_att_db'] for r in rs]))))
    return out
