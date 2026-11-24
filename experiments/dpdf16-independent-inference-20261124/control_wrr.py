"""Rescore phase-16 activation-based pilot at 40 ms control delay, same mixtures."""
import argparse, hashlib, json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import soundfile as sf
from scipy.signal import butter,sosfilt,resample_poly
from rapidfuzz.distance import Levenshtein
from paced_vad import replay,FS,LAG
from activation_wrr import words,WEIGHTS
ASR=None

def run(task):
 global ASR
 from faster_whisper import WhisperModel
 prior,speech,model,vad,whisper,furnace,solar,out=task
 old=json.loads(Path(prior).read_text());kind=old['noise'];snr=old['snr'];dest=Path(out)/Path(prior).name
 x,sr=sf.read(speech,dtype='float32');assert sr==16000
 filt=butter(4,[250,2950],btype='bandpass',fs=FS,output='sos');x=sosfilt(filt,resample_poly(x,3,1)).astype('<f4');x*=.08/np.sqrt(np.mean(x*x))
 n=4*FS+len(x)+FS;raw=np.random.default_rng(8).normal(size=n) if kind=='gaussian' else np.fromfile(furnace if kind=='furnace' else solar,'<f4')[:n];assert len(raw)==n
 raw=sosfilt(filt,raw).astype('<f4');pre=round(old['cutoff_s']*FS);scale=.08*10**(-snr/20)/np.sqrt(np.mean(raw[pre:pre+len(x)]**2));z=(raw[:pre+len(x)+FS]*scale).astype('<f4');z[pre:pre+len(x)]+=x
 assert hashlib.sha256(z.tobytes()).hexdigest()==old['mixture_sha256']
 if ASR is None:ASR=WhisperModel(whisper,device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
 row=dict(noise=kind,snr=snr,cutoff_s=old['cutoff_s'],mixture_sha256=old['mixture_sha256'],reference=old['reference'],raw=old['raw'],modes={})
 for contest in (True,False):
  mode='contest' if contest else 'normal';buffer=30 if contest else 50
  a,_,_,_=replay(z,contest,False,model,vad,analysis_delay=1920);start=pre+LAG+48*buffer;y=a[start:start+len(x)];assert len(y)==len(x)
  seg,_=ASR.transcribe(resample_poly(y,1,3).astype('float32'),language='en',beam_size=1,temperature=0,vad_filter=False,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
  hyp=' '.join(s.text.strip() for s in seg);r,h=words(old['reference']),words(hyp);ops=Levenshtein.editops(r,h);s=sum(o.tag=='replace' for o in ops);d=sum(o.tag=='delete' for o in ops);i=sum(o.tag=='insert' for o in ops)
  row['modes'][mode]={'20ms':old['modes'][mode]['baseline'],'40ms':dict(N=len(r),S=s,D=d,I=i,WRR=100*(len(r)-s-d)/len(r),WER=100*(s+d+i)/len(r),DR=100*d/len(r),hypothesis=hyp)}
 tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(row,indent=2)+'\n');tmp.replace(dest);return str(dest)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('prior');p.add_argument('speech');p.add_argument('model');p.add_argument('vad');p.add_argument('whisper');p.add_argument('furnace');p.add_argument('solar');p.add_argument('--out',required=True);p.add_argument('--workers',type=int,default=3);a=p.parse_args()
 out=Path(a.out);out.mkdir(exist_ok=True);tasks=[(str(p),a.speech,a.model,a.vad,a.whisper,a.furnace,a.solar,str(out)) for p in sorted(Path(a.prior).glob('*_*.json'))];assert len(tasks)==15
 with ProcessPoolExecutor(max_workers=a.workers) as ex:
  for f in as_completed([ex.submit(run,t) for t in tasks]):print(f.result(),flush=True)
 rows=[json.loads(p.read_text()) for p in sorted(out.glob('*_*.json'))];assert len(rows)==15;summary={}
 for noise in ['gaussian','furnace','solar','all']:
  dat=[r for r in rows if noise=='all' or r['noise']==noise];summary[noise]={}
  for mode in ('contest','normal'):
   summary[noise][mode]={k:{m:sum(w*np.mean([r['modes'][mode][k][m] for r in dat if r['snr']==s]) for s,w in WEIGHTS.items()) for m in ('WRR','WER','DR')} for k in ('20ms','40ms')}
 (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(summary,flush=True)
if __name__=='__main__':main()
