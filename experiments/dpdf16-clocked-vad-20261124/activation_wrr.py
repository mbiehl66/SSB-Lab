"""Small paired activation-based WRR pilot, actual CNN-GRU, offline sample clock.
One speech utterance, three noise sources, all five SNRs. No tracker changes.
"""
import argparse,hashlib,json,time,re
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
from scipy.signal import butter,sosfilt,resample_poly
import soundfile as sf
from rapidfuzz.distance import Levenshtein
from paced_vad import replay,FS,LAG
from ssb.radio_server.dpdf import DpdfPackets
WEIGHTS={-10:.05,-5:.325,0:.325,5:.20,10:.10}
ASR=None

def words(s):return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?",s.lower())

def find_activation(raw,scale,model):
    # Noise-only prefix, exact scaling used for scored segment. Measure on the
    # DPDF backend (before front-end and output processing), not on gain output.
    x=(raw[:3*FS+4800]*scale).astype('<f4');d=DpdfPackets(dict(dpdf_path=model,dpdf_profile='dpdfnet8',dpdf_packet_ms=10))
    try:y=np.concatenate([d.process(x[i:i+480]) for i in range(0,len(x),480)])
    finally:d.close()
    u=x[:3*FS].reshape(-1,4800);v=y[LAG:LAG+3*FS].reshape(-1,4800)
    db=10*np.log10(np.maximum(np.mean(u*u,axis=1),1e-15)/np.maximum(np.mean(v*v,axis=1),1e-15))
    # Confirm 300 ms of >= 1 dB suppression; require the extra 500 ms
    # to remain suppressed too, rather than assuming it stays active.
    for j in range(2,len(db)-5):
        if np.all(db[j-2:j+6]>=1):return (j+1+5)*4800,db.tolist()
    return None,db.tolist()

def run(task):
    global ASR
    from faster_whisper import WhisperModel
    speech_path,ref,kind,noise_path,snr,model,vad,whisper,out=task
    dest=Path(out)/f'{kind}_{snr}.json'
    if dest.exists():return str(dest)
    x,sr=sf.read(speech_path,dtype='float32');assert sr==16000
    filt=butter(4,[250,2950],btype='bandpass',fs=FS,output='sos');x=sosfilt(filt,resample_poly(x,3,1)).astype('<f4');x*=.08/np.sqrt(np.mean(x*x))
    n=4*FS+len(x)+FS
    raw=np.random.default_rng(8).normal(size=n) if kind=='gaussian' else np.fromfile(noise_path,'<f4')[:n];assert len(raw)==n
    raw=sosfilt(filt,raw).astype('<f4');pre=int((1.2 if kind=='solar' else .8)*FS)
    # Find a self-consistent onset and exact scored SNR. Reuse same raw prefix.
    for _ in range(5):
        scale=.08*10**(-snr/20)/np.sqrt(np.mean(raw[pre:pre+len(x)]**2));new,trace=find_activation(raw,scale,model)
        if new is None:raise RuntimeError(f'No sustained activation {kind} {snr}')
        if new==pre:break
        pre=new
    else:raise RuntimeError('Activation onset did not converge')
    z=(raw[:pre+len(x)+FS]*scale).astype('<f4');z[pre:pre+len(x)]+=x
    if ASR is None:ASR=WhisperModel(whisper,device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
    def transcribe(y):
        seg,_=ASR.transcribe(resample_poly(y,1,3).astype('float32'),language='en',beam_size=1,temperature=0,vad_filter=False,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
        hyp=' '.join(s.text.strip() for s in seg);a,b=words(ref),words(hyp);ops=Levenshtein.editops(a,b);s=sum(o.tag=='replace' for o in ops);d=sum(o.tag=='delete' for o in ops);i=sum(o.tag=='insert' for o in ops)
        return dict(N=len(a),S=s,D=d,I=i,WRR=100*(len(a)-s-d)/len(a),WER=100*(s+d+i)/len(a),DR=100*d/len(a),hypothesis=hyp)
    row=dict(noise=kind,snr=snr,id=Path(speech_path).stem,reference=ref,cutoff_s=pre/FS,activation_s=pre/FS-.5,noise_attenuation_db=trace,mixture_sha256=hashlib.sha256(z.tobytes()).hexdigest(),raw=transcribe(z[pre:pre+len(x)]),modes={})
    for contest in (True,False):
        base,new=(30,16) if contest else (50,25)
        a,af,ad,_=replay(z,contest,False,model,vad);b,bf,bd,_=replay(z,contest,True,model,vad)
        shift=(base-new)*48;e=a[shift:]-b[:-shift];i=pre+LAG+base*48;j=pre+LAG+new*48
        u=a[i:i+len(x)];v=b[j:j+len(x)];assert len(u)==len(v)==len(x)
        old=transcribe(u);exact=np.array_equal(u,v);candidate=old.copy() if exact else transcribe(v)
        row['modes']['contest' if contest else 'normal']=dict(samples=len(e),equal_samples=int(np.count_nonzero(e==0)),max_abs=float(np.max(abs(e))),scored_exact=bool(exact),vad_frames_exact=af[:min(len(af),len(bf))]==bf[:min(len(af),len(bf))],baseline=old,candidate=candidate)
    tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(row,indent=2)+'\n');tmp.replace(dest);return str(dest)

def main():
    p=argparse.ArgumentParser();p.add_argument('speech');p.add_argument('transcript');p.add_argument('model');p.add_argument('vad');p.add_argument('whisper');p.add_argument('furnace');p.add_argument('solar');p.add_argument('--out',default='activation_wrr');p.add_argument('--workers',type=int,default=3);a=p.parse_args()
    out=Path(a.out);out.mkdir(exist_ok=True);ref=next(l.split(' ',1)[1] for l in Path(a.transcript).read_text().splitlines() if l.startswith(Path(a.speech).stem+' '))
    tasks=[(a.speech,ref,kind,file,snr,a.model,a.vad,a.whisper,str(out)) for kind,file in [('gaussian',None),('furnace',a.furnace),('solar',a.solar)] for snr in WEIGHTS]
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for f in as_completed([ex.submit(run,t) for t in tasks]):print(f.result(),flush=True)
    rows=[json.loads(p.read_text()) for p in sorted(out.glob('*_*.json'))];assert len(rows)==15
    result={}
    for kind in ['gaussian','furnace','solar','all']:
        vals=[r for r in rows if kind=='all' or r['noise']==kind]
        result[kind]={}
        for case in ['raw','contest_baseline','contest_candidate','normal_baseline','normal_candidate']:
            def get(r):return r['raw'] if case=='raw' else r['modes'][case.split('_')[0]][case.split('_')[1]]
            result[kind][case]={m:sum(w*np.mean([get(r)[m] for r in vals if r['snr']==s]) for s,w in WEIGHTS.items()) for m in ['WRR','WER','DR']}
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n');print(result,flush=True)
if __name__=='__main__':main()
