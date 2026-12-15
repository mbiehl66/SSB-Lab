import os
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
import numpy as np, scipy.signal as sig, soundfile as sf, zipfile, csv, io, re, json, time, subprocess, hashlib, sys
from pathlib import Path
from faster_whisper import WhisperModel
from faster_whisper.tokenizer import Tokenizer
from scipy.fft import rfft,irfft
def words(x):return re.findall(r"[a-z0-9]+(?:'[a-z]+)?",x.lower().replace('’',"'"))
def counts(ref,hyp):
    a,b=words(ref),words(hyp);dp=[[(j,0,0,j) for j in range(len(b)+1)]]
    for i,x in enumerate(a,1):
        row=[(i,0,i,0)]
        for j,y in enumerate(b,1):
            if x==y:row.append(dp[-1][j-1]);continue
            s=dp[-1][j-1];d=dp[-1][j];ins=row[-1]
            row.append(min((s[0]+1,s[1]+1,s[2],s[3]),(d[0]+1,d[1],d[2]+1,d[3]),(ins[0]+1,ins[1],ins[2],ins[3]+1),key=lambda t:t[0]))
        dp.append(row)
    return (len(a),*dp[-1][-1][1:])
def p(x):return np.mean(np.asarray(x,dtype='f8')**2)
def db(a,b):return 10*np.log10(max(a,1e-20)/max(b,1e-20))
def sisdr(y,s):
    y=y-np.mean(y);s=s-np.mean(s);proj=s*(np.dot(y,s)/np.dot(s,s));return db(p(proj),p(y-proj))
root=Path('/mnt/data');z=zipfile.ZipFile(root/'SSB_LibriSpeech_FLAC_part_04.zip');names={x.rsplit('/',1)[-1][:-5]:x for x in z.namelist() if '/test/' in x and x.endswith('.flac')};rs=list(csv.DictReader(io.TextIOWrapper(z.open(next(x for x in z.namelist() if x.endswith('utterance_boundaries.csv'))))));clips=[];seen=set()
# Deterministic speaker-disjoint selection: first complete utterance 7-14 s with >=18 words, >=6s preceding audio, sorted ID.
for cid in sorted(names):
    sp=cid.split('_')[1]
    if sp in seen:continue
    rows=[r for r in rs if r['clip_id']==cid and r['scored']=='1' and 7<=float(r['end_s'])-float(r['start_s'])<=14 and float(r['start_s'])>=6 and len(words(r['reference_text']))>=18]
    if not rows:continue
    r=rows[0];a,b=map(float,(r['start_s'],r['end_s']));x,sr=sf.read(io.BytesIO(z.read(names[cid])),dtype='float32');assert sr==16000
    x=x[round((a-6)*sr):round(b*sr)];clips.append((cid,r['utterance_id'],r['reference_text'],x));seen.add(sp)
    if len(clips)==20:break

from bisect import bisect_left,insort
ROOT=Path(__file__).resolve().parent
def rollingq(x,n,q):
    a=[];out=[]
    for i,v in enumerate(x):
        insort(a,v)
        if i>=n:a.pop(bisect_left(a,x[i-n]))
        out.append(a[int(q*(len(a)-1))])
    return np.array(out)
def smooth(x,a,b):
    t=np.clip((x-a)/(b-a),0,1);return t*t*(3-2*t)
def evidence(trace):
    ratios=np.maximum(trace[:,1:3],1e-6)
    refs=np.maximum(1.,np.stack([rollingq(ratios[:,i],188,.2) for i in range(2)],axis=1))
    v=10*np.log10(np.max(ratios/refs,axis=1));q=rollingq(v,750,.9)
    return v,q

def gate(y,trace,method,v,q):
    d={'g1.5':1.5,'g3':3,'g4.5':4.5,'g6':6,'g9':9,'guard6':6,'slow6':6,'adaptive':12}[method]
    depth=np.full(len(v),d,dtype=float);op,cl=8,240
    if method=='adaptive':depth=12*smooth(q,6,9)*(1-smooth(q,15,19))
    if method=='slow6':op,cl=4,480
    if method=='guard6':
        conf=np.zeros(len(v));c=0
        for j,h in enumerate(trace[:,3]):
            c=max(h,c*np.exp(-512/48000/.18));conf[j]=c
        depth*=1-smooth(conf,.15,.65);op,cl=4,480
    target=-depth*(1-smooth(v,.5,4.5));g=[];old=0
    for a in target:
        tau=(op if a>old else cl)/1000
        old+=(a-old)*(1-np.exp(-512/48000/tau));g.append(old)
    idx=np.searchsorted(trace[:,0],np.arange(len(y))*3+2048,side='right')-1
    gain=10**(np.asarray(g)[np.maximum(idx,0)]/20)
    return y*gain.astype('f4'),float(np.median(depth))

asr=WhisperModel(str(ROOT/'asr'),device='cpu',compute_type='int8',cpu_threads=1,local_files_only=True)
tok=Tokenizer(asr.hf_tokenizer,asr.model.is_multilingual,task='transcribe',language='en');prompt=asr.get_prompt(tok,[],without_timestamps=True)
sos=sig.butter(4,[250,2950],btype='bandpass',fs=16000,output='sos')
fields=['sample','clip','utterance','snr','level','method','N','S','D','I','WRR','noise_att_db','pause_att_db','SI_SDR_db','median_depth','reference','hypothesis','input_sha256','output_sha256']
file=Path('observations.csv');existing=set()
if file.exists():existing={(r['clip'],float(r['snr']),r['method']) for r in csv.DictReader(file.open())}
methods=os.environ.get('METHODS','harmonic g1.5 g3 g4.5 g6 g9 guard6 slow6 adaptive').split();levels={-15:9,-12.5:9,-10:9,-7.5:9,-5:8}
with file.open('a',newline='') as fout:
 wr=csv.DictWriter(fout,fieldnames=fields)
 if file.stat().st_size==0:wr.writeheader();fout.flush()
 for ci in [int(v) for v in os.environ['CLIPS'].split()]:
  cid,uid,ref,raw=clips[ci]
  for snr in [float(v) for v in os.environ.get('SNRS','-10 -5 -15 -12.5 -7.5').split()]:
   level=levels[snr];chosen=methods if os.environ['PHASE']=='development' else { -15:['harmonic','slow6','guard6'], -12.5:['harmonic','g9','guard6'], -10:['harmonic','g3','guard6'], -7.5:['harmonic','slow6','guard6'], -5:['harmonic','warm','guard6']}[snr];todo=[m for m in chosen if (cid,snr,m) not in existing]
   if not todo:continue
   clean=sig.sosfiltfilt(sos,np.r_[np.zeros(64000),raw,np.zeros(32000)]).astype('f4');start=160000;end=len(clean)-32000
   clean*=.035/np.sqrt(p(clean[start:end]));rng=np.random.default_rng(91251+ci);noise=sig.sosfiltfilt(sos,rng.standard_normal(len(clean))).astype('f4');noise*=np.sqrt(p(clean[start:end])/p(noise[start:end])*10**(-snr/10));mix=clean+noise
   y48=sig.resample_poly(mix,3,1).astype('f4');y48.tofile('in.f32');variants=['harmonic']+([m for m in ['baseline','warm'] if m in todo]);subprocess.check_output(['node',str(ROOT/'gate_trace.cjs'),'in.f32','cf_',str(level),*variants],text=True)
   trace=np.array(json.loads(Path('cf_harmonic.json').read_text()));v,q=evidence(trace);yy={m:sig.resample_poly(np.fromfile('cf_'+m+'.f32',dtype='f4'),1,3)[:len(mix)] for m in variants}
   for m in todo:
    d=0
    if m=='NR off':y=mix
    elif m in yy:y=yy[m]
    else:y,d=gate(yy['harmonic'],trace,m,v,q)
    target=y[start:end];target=target*(.05/max(np.sqrt(p(target)),1e-8));features=asr.feature_extractor(np.r_[target,np.zeros(1600,'f4')],padding=0);enc=asr.encode(features);result=asr.model.generate(enc,[prompt],beam_size=1,max_length=96,suppress_tokens=[-1],suppress_blank=True)[0];hyp=tok.decode(result.sequences_ids[0]).strip();N,S,D,I=counts(ref,hyp)
    row=dict(sample=os.environ['PHASE'],clip=cid,utterance=uid,snr=snr,level=level,method=m,N=N,S=S,D=D,I=I,WRR=100*(N-S-D)/N,noise_att_db=db(p(mix[32000:60000]),p(y[32000:60000])),pause_att_db=db(p(mix[-16000:]),p(y[-16000:])),SI_SDR_db=sisdr(y[start:end],clean[start:end]),median_depth=d,reference=ref,hypothesis=hyp,input_sha256=hashlib.sha256(mix.tobytes()).hexdigest(),output_sha256=hashlib.sha256(y.tobytes()).hexdigest())
    wr.writerow(row);fout.flush();os.fsync(fout.fileno());print(snr,cid,m,round(row['WRR'],1),round(row['pause_att_db'],1),flush=True)
