"""Replay the pinned SSB app tracker and worklet DSP, then score with Whisper."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k]='1'
import csv, hashlib, io, json, pathlib, struct, subprocess, sys, time, zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
from scipy import signal
import soundfile as sf
from faster_whisper import WhisperModel
ROOT=pathlib.Path(__file__).resolve().parent.parent
WORK=ROOT.parent
SOURCES=WORK/'project_sources'
FS=48000
ANCH=[-10,-5,0,5,10]
def rms(x):return np.sqrt(np.mean(x*x)+1e-20)
def bp(x):
    return signal.sosfilt(signal.butter(4,[250,2950],fs=FS,btype='bandpass',output='sos'),x)
def corpus():
    z=zipfile.ZipFile(SOURCES/'20-SSB_LibriSpeech_FLAC_part_04.zip')
    names={pathlib.Path(n).stem:n for n in z.namelist() if n.endswith('.flac')}
    rs=csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/utterance_boundaries.csv').decode()))
    ban={'260','7021','2830','3570','121','5639','8230','237','4992','5142','2961','4446','1284','61'}
    seen=set();out=[]
    for r in rs:
        cid=r['clip_id'];sp=cid.split('_')[1];a=float(r['start_s']);b=float(r['end_s'])
        if cid not in names or not cid.startswith('dev_') or sp in seen or sp in ban or r['scored']!='1' or not 4.5<=b-a<=12 or b>45 or len(r['reference_text'].split())<12:continue
        seen.add(sp)
        x,fs=sf.read(io.BytesIO(z.read(names[cid])))
        x=x[round(a*fs):round(b*fs)]
        g=np.gcd(fs,FS);x=signal.resample_poly(x,FS//g,fs//g)
        x=bp(x);x*=.05/rms(x)
        out.append((sp,r['utterance_id'],r['reference_text'],x))
        if len(out)==8:break
    assert len(out)==8
    return out
def noises():
    out={}
    for name,fn in [('solar1a','12-Solar-noise-1a.mp4'),('solar2a','15-Solar-noise-2a.mp4')]:
        raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(SOURCES/fn),'-ac','1','-ar',str(FS),'-f','f32le','pipe:1'])
        out[name]=np.frombuffer(raw,'<f4').astype(float)
    return out
def loop(x,n,offset):
    x=np.roll(x,-offset);out=x.copy();k=int(.1*FS);w=np.linspace(0,1,k)
    while len(out)<n:out=np.r_[out[:-k],out[-k:]*(1-w)+x[:k]*w,x[k:]]
    return out[:n]
def init():
    global node,model
    node=subprocess.Popen(['node',str(ROOT/'src/render.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    model=WhisperModel(str(WORK/'work7300/model'),device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
def readn(f,n):
    b=f.read(n)
    if len(b)!=n:raise RuntimeError(f'Node returned {len(b)} of {n} bytes')
    return b
def score(x,ref):
    x=signal.resample_poly(x.astype(float),1,3).astype('float32')
    seg,_=model.transcribe(x,beam_size=2,temperature=0,condition_on_previous_text=False,
        vad_filter=False,language='en',without_timestamps=True,max_new_tokens=64)
    hyp=' '.join(s.text.strip() for s in seg)
    import re
    a=re.findall(r"[a-z0-9']+",ref.lower());b=re.findall(r"[a-z0-9']+",hyp.lower())
    prev=[(0,0,j) for j in range(len(b)+1)]
    for i,aa in enumerate(a,1):
        row=[(0,i,0)]
        for j,bb in enumerate(b,1):
            q=prev[j-1];sub=(q[0]+(aa!=bb),q[1],q[2])
            q=prev[j];dele=(q[0],q[1]+1,q[2])
            q=row[j-1];ins=(q[0],q[1],q[2]+1)
            row.append(min([sub,dele,ins],key=sum))
        prev=row
    s,d,i=prev[-1];return len(a),len(a)-s-d,s,d,i
def job(args):
    sp,uid,ref,clean,source,condition,index,noise,snr=args
    lead=3*FS;tail=FS; n=lead+len(clean)+tail
    if source=='solar2a':z=loop(noise,n,int(index*len(noise)/8))
    else:
        start=round(index*max(0,len(noise)-n)/7);z=noise[start:start+n].copy()
    t=np.arange(n)/FS
    if condition!='steady':
        shifts=np.where(t<7,0,np.where(t<11,8,-11)) if condition=='jumps' else 2*np.sin(2*np.pi*t/8)
        z=np.real(signal.hilbert(z)*np.exp(2j*np.pi*np.cumsum(shifts)/FS))
    sl=slice(lead,lead+len(clean))
    z*=rms(clean)/rms(bp(z)[sl])*10**(-snr/20)
    x=np.pad(clean,(lead,tail))+z
    x*=min(1,.95/np.max(np.abs(x)))
    x=np.pad(x,(0,(-len(x))%128)).astype('<f4')
    node.stdin.write(struct.pack('<I',len(x)));node.stdin.write(x.tobytes());node.stdin.flush()
    size=struct.unpack('<I',readn(node.stdout,4))[0]
    meta=json.loads(readn(node.stdout,size))
    n=struct.unpack('<I',readn(node.stdout,4))[0]
    off=np.frombuffer(readn(node.stdout,n*4),'<f4')
    on=np.frombuffer(readn(node.stdout,n*4),'<f4')
    # SsbLiveProcessor has a 2048-sample STFT delay.
    start=lead+2048
    rows=[];cache={}
    for method,y in [('bypass',off),('app_solar',on)]:
        y=y[start:start+len(clean)]
        digest=hashlib.sha256(y.tobytes()).hexdigest()
        if digest not in cache:cache[digest]=score(y,ref)
        N,H,S,D,I=cache[digest]
        rows.append(dict(source=source,condition=condition,speaker=sp,utterance=uid,snr=snr,
            method=method,N=N,H=H,S=S,D=D,I=I,output_sha=digest,
            scans=meta['scans'],locked_scans=meta['locked'],peak_notches=meta['peak'],
            events=json.dumps(meta['events'],separators=(',',':'))))
    return rows
def main():
    c=corpus();noise=noises()
    jobs=[(sp,uid,ref,x,source,condition,i,noise[source],snr)
        for source in ['solar1a','solar2a'] for condition in ['steady','jumps','drift']
        for i,(sp,uid,ref,x) in enumerate(c) for snr in ANCH]
    if len(sys.argv)>1:jobs=jobs[:int(sys.argv[1])]
    rows=[];t=time.monotonic()
    with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
        futures=[pool.submit(job,j) for j in jobs]
        for f in as_completed(futures):
            rows.extend(f.result())
            if len(rows)%40==0:print(len(rows),'outputs',round(time.monotonic()-t),'s',flush=True)
    out=ROOT/'results';out.mkdir(exist_ok=True)
    rows.sort(key=lambda r:(r['source'],r['condition'],r['speaker'],r['snr'],r['method']))
    fn='pilot.csv' if len(sys.argv)>1 else 'counts.csv'
    with (out/fn).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print('complete',len(rows),'outputs',round(time.monotonic()-t),'s',flush=True)
if __name__=='__main__':main()
