#!/usr/bin/env python3
"""Paced recorded-radio input through real DPDF/VAD with one-shot inference faults."""
import argparse,hashlib,json,time,threading
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from ssb.radio_server.dpdf import DpdfPackets
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.legacy import LegacyPipeline
from ssb.radio_server.profiles import RATE

INJECT=[]; LOCK=threading.Lock(); CALLS=0

def main():
 global INJECT,CALLS
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',required=True,type=Path);p.add_argument('--sample',required=True,type=Path);p.add_argument('--fault',choices=('none','delay25','delay80','delay120','exception','repeat_exception'),required=True);p.add_argument('--mode',choices=('contest','normal'),default='contest');p.add_argument('--block',type=int,default=256);p.add_argument('--seconds',type=float,default=8);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
 cfg=json.loads(a.config.read_text());cfg['recover_inference']=True
 audio,sr=sf.read(str(a.sample),dtype='float32',always_2d=True); audio=audio[:,0]
 if sr!=RATE:audio=resample_poly(audio,RATE,int(sr)).astype(np.float32)
 audio=np.asarray(audio[:round(a.seconds*RATE)],dtype=np.float32)
 if len(audio)<a.seconds*RATE*.95:raise RuntimeError('Recorded sample shorter than requested fault trial')
 if a.fault=='delay25': delay=25
 elif a.fault=='delay80': delay=80
 elif a.fault=='delay120': delay=120
 else:delay=0
 targets={'none':[],'delay25':[100],'delay80':[100],'delay120':[100],'exception':[100],'repeat_exception':[100,190,280]}[a.fault]
 INJECT=[];CALLS=0
 original=DpdfPackets.process; events=[]
 def injected(self,packet):
  global CALLS,INJECT
  with LOCK:
   idx=CALLS;CALLS+=1; fault=idx in targets and idx not in INJECT
   if fault:INJECT.append(idx)
  if fault:
   start=time.monotonic_ns(); item={'call':idx,'start_monotonic_ns':start,'fault':a.fault}
   if a.fault.startswith('delay'):
    time.sleep(delay/1000);item['actual_delay_ms']=(time.monotonic_ns()-start)/1e6
   elif a.fault in ('exception','repeat_exception'):
    item['exception']='Injected one-shot RuntimeError';events.append(item);raise RuntimeError('INJECTED_ONE_SHOT_MODEL_FAILURE')
   events.append(item)
  return original(self,packet)
 DpdfPackets.process=injected
 pipe=None; out_levels=[]; block_times=[]; states=[]; start=time.monotonic(); next_due=start; error=None
 try:
  pipe=LegacyPipeline(Receiver('af'), 'dpdfnet', a.mode=='contest', cfg)
  for off in range(0,len(audio),a.block):
   block=audio[off:off+a.block]
   if not len(block):break
   t0=time.monotonic();y=pipe.process(block);t1=time.monotonic()
   if y.shape!=block.shape or not np.isfinite(y).all():raise RuntimeError('audio processing stopped or returned invalid samples')
   rms=float(np.sqrt(np.mean(np.square(y,dtype=np.float64))));peak=float(np.max(np.abs(y)))
   out_levels.append((rms,peak));block_times.append((t1-t0)*1000)
   if off%48000<a.block:
    s=pipe.legacy.schedule_state(); states.append({'elapsed_s':round(t1-start,4),'input_samples':off+len(block),'audio_nonzero':bool(np.any(np.abs(y)>1e-8)),'worker':s})
   next_due += len(block)/RATE
   pause=next_due-time.monotonic()
   if pause>0:time.sleep(pause)
  # Drain in-flight model calls and preserve the stream's actual end; no stale audio is replayed.
  deadline=time.monotonic()+2
  while time.monotonic()<deadline:
   s=pipe.legacy.schedule_state(); r=s['neural']['recovery']
   if s['neural']['pending']==0 and not s['neural']['error'] and (a.fault=='none' or r['recovered']>0 or not r['waiting']):break
   time.sleep(.01)
  final=pipe.legacy.schedule_state()
 except Exception as e:
  error=repr(e);final=pipe.legacy.schedule_state() if pipe else {}
 finally:
  if pipe:pipe.close()
  DpdfPackets.process=original
 def digest(path):
  h=hashlib.sha256()
  with path.open('rb') as f:
   for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
  return h.hexdigest()
 valid=[x for x in events if 'actual_delay_ms' in x or 'exception' in x]
 result={'fault':a.fault,'config':str(a.config),'mode':a.mode,'block_samples':a.block,'seconds_requested':a.seconds,'seconds_processed':len(audio)/RATE,'source_sample':str(a.sample),'source_sha256':digest(a.sample),'source_rate_hz':sr,'sample_rate_hz':RATE,'fault_targets_call_index':targets,'injection_events':events,'injection_fired':len(valid)==len(targets),'audio_processing_error':error,'audio_samples_returned':len(audio),'output_nonzero_blocks':sum(r>1e-8 for r,_ in out_levels),'output_blocks':len(out_levels),'output_rms_dbfs':{'min':round(20*np.log10(max(min((r for r,_ in out_levels),default=0),1e-7)),2),'max':round(20*np.log10(max(max((r for r,_ in out_levels),default=0),1e-7)),2)},'output_peak_dbfs_max':round(20*np.log10(max(max((v for _,v in out_levels),default=0),1e-7)),2),'call_duration_ms':{'p50':round(float(np.percentile(block_times,50)),3),'p95':round(float(np.percentile(block_times,95)),3),'p99':round(float(np.percentile(block_times,99)),3),'max':round(max(block_times,default=0),3)},'snapshots':states,'final_scheduler':final,'limitations':'recorded AF replay; fault delays/exceptions injected into DpdfPackets.process; not live RF or CoreAudio; no model weights or DSP coefficients changed'}
 a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='snapshots'},indent=2))
 if not result['injection_fired'] or error:raise SystemExit(1)
if __name__=='__main__':main()
