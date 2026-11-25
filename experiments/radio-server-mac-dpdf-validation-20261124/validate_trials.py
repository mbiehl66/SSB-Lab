#!/usr/bin/env python3
"""Instantiate and process one real model-backed block per config, offline."""
import argparse,json,pathlib,time
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--configs',required=True);p.add_argument('--out',required=True);a=p.parse_args()
root=pathlib.Path(a.configs);sysroot=pathlib.Path(__file__).resolve().parents[2]/'app'/'SSB_Speech_Lab_v4_2_0'
import sys;sys.path.insert(0,str(sysroot))
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.filters import Pipeline
from ssb.radio_server.legacy import LegacyPipeline
rows=[]
for path in sorted(root.glob('*.json')):
    cfg=json.loads(path.read_text());name=path.stem
    contest=name.startswith('contest');block=256 if contest else 512
    receiver=Receiver('if',12000,'usb');pipe=None
    started=time.perf_counter()
    try:
        pipe=LegacyPipeline(receiver,'dpdfnet',contest,cfg)
        y=pipe.process(np.zeros(block,dtype='<f4'))
        if y.shape!=(block,) or not np.isfinite(y).all():raise RuntimeError('invalid output')
        legacy=pipe.legacy
        rows.append({'name':name,'ok':True,'block':block,'config_mode':'scheduled' if cfg['scheduled_neural'] else 'baseline',
                     'elapsed_start_and_one_block_ms':round((time.perf_counter()-started)*1000,3),
                     'profile':legacy.dpdf.profile,'native_sample_rate':legacy.dpdf.native_sr,
                     'dpdf_packet_ms':legacy.dpdf.packet_size//48,'dpdf_buffer_ms':legacy.config['dpdf_buffer_ms'],
                     'vad_mode':cfg['vad']['mode'],'vad_worker':legacy.schedule_state()['vad'] if hasattr(legacy,'schedule_state') else legacy.vad.state(),
                     'output_samples':len(y)})
    except Exception as exc:rows.append({'name':name,'ok':False,'error':repr(exc)})
    finally:
        if pipe is not None:pipe.close()
        else:receiver.reset()
if len(rows)!=8 or not all(r['ok'] for r in rows):raise SystemExit(json.dumps(rows,indent=2))
pathlib.Path(a.out).write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(rows,indent=2))
