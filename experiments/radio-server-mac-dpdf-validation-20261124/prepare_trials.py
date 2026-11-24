#!/usr/bin/env python3
"""Create the eight user-specified DPDF/VAD settings without changing defaults."""
import argparse,hashlib,json,pathlib
p=argparse.ArgumentParser();p.add_argument('--dpdf',required=True);p.add_argument('--vad',required=True);p.add_argument('--out',required=True);a=p.parse_args()

def sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
if sha(a.dpdf)!='cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37':raise SystemExit('Unexpected DPDF model')
if sha(a.vad)!='e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0':raise SystemExit('Unexpected CNN-GRU VAD model')
root=pathlib.Path(a.out);(root/'configs').mkdir(parents=True,exist_ok=True)
rows=[
 ('contest_baseline','contest',256,20,30,False,30),
 ('contest_async_a','contest',256,10,30,True,30),
 ('contest_async_b','contest',256,10,24,True,30),
 ('contest_async_c','contest',256,10,35,True,None),
 ('normal_baseline','normal',512,20,50,False,50),
 ('normal_async_a','normal',512,10,35,True,50),
 ('normal_async_b','normal',512,10,25,True,50),
 ('normal_async_c','normal',512,10,45,True,50),
]
manifest=[]
for name,mode,block,packet,buffer,scheduled,reference in rows:
 cfg={'dpdf_path':str(pathlib.Path(a.dpdf).resolve()),'dpdf_profile':'dpdfnet8',
      'dpdf_packet_ms':packet,'dpdf_buffer_ms':buffer,'dpdf_lag_samples':2654,
      'scheduled_neural':scheduled,'async_tracking':False,
      'furnace':False,'solar':False,'auto_notch':False,
      'params':{},'output':{},
      'vad':{'mode':'cnn_gru','model_path':str(pathlib.Path(a.vad).resolve()),
             'attack_ms':40,'hold_ms':120,'release_ms':300,'threshold':0.5}}
 if scheduled:cfg['vad_control_ms']=40
 if reference is not None and scheduled:cfg['reference_buffer_ms']=reference
 (root/'configs'/f'{name}.json').write_text(json.dumps(cfg,indent=2)+'\n')
 manifest.append({'name':name,'mode':mode,'capture_block':block,'capture_block_ms':block/48,
                  'dpdf_packet_ms':packet,'dpdf_buffer_ms':buffer,'scheduled_neural':scheduled,
                  'vad_control_ms':40 if scheduled else None,'reference_buffer_ms':reference if scheduled else None,
                  'startup_compensation':'enabled' if scheduled and reference is not None else ('omitted: 35 ms contest buffer exceeds 30 ms reference' if scheduled else 'not applicable')})
meta={'models':{'dpdf_sha256':sha(a.dpdf),'vad_sha256':sha(a.vad)},'settings':manifest,
      'shared_settings':{'dpdf_profile':'dpdfnet8','dpdf_lag_samples':2654,'bandpass':'worklet defaults (250–2950 Hz)','blanking':'mode worklet defaults (contest classic)','output':'existing output worklet defaults, RMS/restoration enabled','vad':'CNN-GRU v7, attack=40 ms, hold=120 ms, release=300 ms, threshold=0.5','interference_trackers':False,'optional_server_af_filters':False}}
(root/'configuration-manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
print(json.dumps(meta,indent=2))
