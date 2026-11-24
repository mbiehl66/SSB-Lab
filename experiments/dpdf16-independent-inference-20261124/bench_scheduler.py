import sys,time,json
from pathlib import Path
import numpy as np
from paced_vad import replay
from ssb.radio_server.scheduled_neural import ScheduledNeural
import os
MODEL=os.environ.get('SSB_TEST_DPDF_PATH','/mnt/data/dpdfnet8_ssb_step1000.onnx');VAD=os.environ.get('SSB_TEST_VAD_PATH','/tmp/vad_v7_cnn_gru.pt');CONTROL=int(os.environ.get('CONTROL_MS','20'))
x=np.fromfile(os.environ.get('AF_PCM','/mnt/data/radio_server_phase4/af_test.f32'),'<f4')[:int(sys.argv[1])*48000];rows=[]
contest=sys.argv[2]=='contest';base,block=(30,256) if contest else (50,512)
ref,_,_,_=replay(x,contest,False,MODEL,VAD,analysis_delay=CONTROL*48)
for buf in map(int,sys.argv[3:]):
 cfg=dict(dpdf_path=MODEL,dpdf_profile='dpdfnet8',dpdf_packet_ms=10,dpdf_buffer_ms=buf,dpdf_lag_samples=2654,reference_buffer_ms=base,vad_control_ms=CONTROL,params=dict(enable_bandpass=True,enable_blanker=True,enable_notch=False),output={},vad=dict(mode='cnn_gru',model_path=VAD))
 d=ScheduledNeural('dpdfnet',contest,cfg);a=[];tim=[];late=[]
 try:
  start=time.monotonic()
  for i in range(0,len(x),block):
   due=start+(i+block)/48000;time.sleep(max(0,due-time.monotonic()));t=time.monotonic();a.append(d.process(x[i:i+block]));end=time.monotonic();tim.append((end-t)*1000);late.append(max(0,end-due-block/48000)*1000)
  y=np.concatenate(a);shift=(base-buf)*48;u=ref[shift:];v=y[:len(u)];e=u-v
  row=dict(mode='contest' if contest else 'normal',buffer_ms=buf,block=block,seconds=len(x)/48000,relative_error=float(np.linalg.norm(e)/np.linalg.norm(u)),equal_samples=int(np.sum(e==0)),samples=len(e),p99_ms=float(np.percentile(tim,99)),max_ms=max(tim),late=sum(t>0 for t in late),blocks=len(tim),monitor=d.monitor,state=d.schedule_state())
  rows.append(row);Path('scheduler_'+sys.argv[2]+'_'+str(sys.argv[1])+'_'+str(CONTROL)+'.json').write_text(json.dumps(rows,indent=2)+'\n');print(row,flush=True)
 finally:d.close()
