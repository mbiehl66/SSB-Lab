#!/usr/bin/env python3
"""Run one receive-only hardware trial with probes, playback, state, and ps samples."""
import argparse,csv,json,os,pathlib,statistics,subprocess,sys,time,urllib.error,urllib.request,datetime
p=argparse.ArgumentParser();p.add_argument('--name',required=True);p.add_argument('--mode',choices=('contest','normal'),required=True)
p.add_argument('--block',type=int,required=True);p.add_argument('--config',required=True);p.add_argument('--input-device',type=int,required=True)
p.add_argument('--output-device',type=int,required=True);p.add_argument('--seconds',type=int,default=60);p.add_argument('--serial')
p.add_argument('--transport-age-ms',type=int,required=True);p.add_argument('--dsp-backlog-ms',type=int,required=True)
p.add_argument('--sideband',choices=('usb','lsb'),default='usb');p.add_argument('--adaptive-jitter',action='store_true');p.add_argument('--slow-client',action='store_true');p.add_argument('--stop-on-fatal',action='store_true');p.add_argument('--app',required=True);p.add_argument('--out',required=True);a=p.parse_args()
root=pathlib.Path(a.out);root.mkdir(parents=True,exist_ok=True);app=pathlib.Path(a.app).resolve();config=pathlib.Path(a.config).resolve()
run={'name':a.name,'mode':a.mode,'block_samples':a.block,'input_mode':'12kHz IF','carrier_hz':12000,'sideband':a.sideband,
     'input_device':a.input_device,'output_device':a.output_device,'requested_seconds':a.seconds,'config':str(config),
     'transport_age_ms':a.transport_age_ms,'dsp_backlog_ms':a.dsp_backlog_ms,
     'serial':a.serial,'adaptive_jitter':a.adaptive_jitter,'slow_client':a.slow_client,'recover_inference':True,'stop_on_fatal':a.stop_on_fatal,'tune_enabled':False,'ptt_enabled':False,'started_local':datetime.datetime.now().astimezone().isoformat()}
(root/'request.json').write_text(json.dumps(run,indent=2)+'\n')
py=sys.executable;env=os.environ.copy();env.pop('SSB_RADIO_TOKEN',None)
args=[py,'-m','ssb.radio_server.server','--device',str(a.input_device),'--input','if','--carrier','12000','--sideband',a.sideband,
      '--mode',a.mode,'--block',str(a.block),'--legacy-dsp','dpdfnet','--dsp-settings',str(config)]
args += ['--transport-age-ms',str(a.transport_age_ms),'--dsp-backlog-ms',str(a.dsp_backlog_ms)]
if a.serial:args += ['--serial',a.serial]
serverlog=(root/'server.log').open('w');server=subprocess.Popen(args,cwd=app,env=env,stdout=serverlog,stderr=subprocess.STDOUT)
base='http://127.0.0.1:8765';states=(root/'state.jsonl').open('w');errors=(root/'state-errors.jsonl').open('w')
clients={};procfile=None;summary={**run,'server_pid':server.pid}

def state():
 with urllib.request.urlopen(base+'/v1/state',timeout=1.0) as r:return json.load(r)

def proc_tree(pid):
 raw=subprocess.check_output(['/bin/ps','-A','-o','pid=,ppid=,%cpu=,rss=,comm='],text=True)
 rows=[]
 for line in raw.splitlines():
  q=line.strip().split(None,4)
  if len(q)<5:continue
  try:rows.append((int(q[0]),int(q[1]),float(q[2]),int(q[3]),q[4]))
  except ValueError:continue
 descendants={pid};changed=True
 while changed:
  changed=False
  for r in rows:
   if r[1] in descendants and r[0] not in descendants:descendants.add(r[0]);changed=True
 return [r for r in rows if r[0] in descendants]

try:
 deadline=time.monotonic()+30
 while time.monotonic()<deadline:
  if server.poll() is not None:raise RuntimeError(f'server exited early with {server.returncode}')
  try:initial=state();break
  except Exception:time.sleep(.25)
 else:raise RuntimeError('server did not become ready within 30 seconds')
 summary['initial_state']=initial
 # Validate live config before attaching load.
 if initial.get('audio',{}).get('running') is not True:raise RuntimeError('audio capture not running')
 if initial.get('legacy_dsp',{}).get('engine')!='dpdfnet':raise RuntimeError('DPDF pipeline not active')
 (root/'initial-state.json').write_text(json.dumps(initial,indent=2)+'\n')
 common=[py,'-m','ssb.radio_server.probe',base,'--same-host','--seconds',str(a.seconds)]
 for label,stream in [('raw_probe','raw'),('processed_probe','processed')]:
  f=(root/f'{label}.json').open('w');clients[label]=(subprocess.Popen(common+['--stream',stream],cwd=app,env=env,stdout=f,stderr=subprocess.STDOUT),f)
 f=(root/'playback.json').open('w')
 clients['playback']=(subprocess.Popen([py,'-m','ssb.radio_server.listen',base,'--device',str(a.output_device),'--seconds',str(a.seconds)] + (['--adaptive-jitter'] if a.adaptive_jitter else []),cwd=app,env=env,stdout=f,stderr=subprocess.STDOUT),f)
 if a.slow_client:
  project=app.parent.parent;f=(root/'slow-client.log').open('w')
  cmd=[py,str(project/'experiments/radio-server-mac-continuity-20261124/client_jitter.py'),'--url',base,'--seconds',str(a.seconds),'--pause-ms','150','--period-ms','1000','--out',str(root/'slow-client.json')]
  clients['slow_client']=(subprocess.Popen(cmd,cwd=project,env=env,stdout=f,stderr=subprocess.STDOUT),f)
 with (root/'process.csv').open('w',newline='') as pf:
  w=csv.writer(pf);w.writerow(['elapsed_s','process_count','sampled_cpu_pct_sum','rss_sum_kb','processes_json'])
  start=time.monotonic();next_poll=start;recovery_wait_start=None
  while any(proc.poll() is None for proc,_ in clients.values()):
   now=time.monotonic()
   if now>=next_poll:
    try:
     s=state();states.write(json.dumps({'elapsed_s':round(now-start,3),'state':s},separators=(',',':'))+'\n');states.flush()
     if a.stop_on_fatal:
      audio=s.get('audio',{});dsp=audio.get('dsp_worker') or {};legacy=s.get('legacy_dsp') or {};sched=legacy.get('scheduler') or {};neural=sched.get('neural') or {};recovery=neural.get('recovery') or {};monitor=legacy.get('monitor') or {}
      if recovery.get('waiting'):
       recovery_wait_start=recovery_wait_start or now
      else:recovery_wait_start=None
      fatal=(not audio.get('running') or audio.get('overflows',0)>0 or audio.get('input_missing_packets',0)>0
             or dsp.get('error') or dsp.get('dropped',0)>0 or neural.get('error')
             or monitor.get('missingSamples',0)>0 or monitor.get('latePackets',0)>0
             or (recovery_wait_start and now-recovery_wait_start>5))
      if fatal:
       summary['early_abort_reason']={'audio_running':audio.get('running'),'input_overflows':audio.get('overflows'),
          'input_missing_packets':audio.get('input_missing_packets'),'dsp_error':dsp.get('error'),
          'dsp_dropped':dsp.get('dropped'),'inference_error':neural.get('error'),
          'neural_missing_samples':monitor.get('missingSamples'),'neural_late_packets':monitor.get('latePackets'),
          'recovery_waiting_seconds':round(now-recovery_wait_start,2) if recovery_wait_start else 0}
       for proc,_ in clients.values():
        if proc.poll() is None:proc.terminate()
       break
    except Exception as exc:errors.write(json.dumps({'elapsed_s':round(now-start,3),'error':repr(exc)})+'\n');errors.flush()
    ps=proc_tree(server.pid)
    w.writerow([round(now-start,3),len(ps),round(sum(x[2] for x in ps),3),sum(x[3] for x in ps),json.dumps([{'pid':x[0],'ppid':x[1],'cpu_pct':x[2],'rss_kb':x[3],'command':x[4]} for x in ps])]);pf.flush()
    next_poll=now+1
   if server.poll() is not None:break
   time.sleep(.05)
 for k,(proc,f) in clients.items():
  try:summary[k+'_exit']=proc.wait(timeout=30)
  except subprocess.TimeoutExpired:proc.terminate();summary[k+'_exit']='timeout'
  f.close()
 summary['elapsed_s']=round(time.monotonic()-start,3)
 try:summary['final_state']=state()
 except Exception as exc:summary['final_state_error']=repr(exc)
except Exception as exc:
 summary['error']=repr(exc)
 for k,(proc,f) in clients.items():
  if proc.poll() is None:proc.terminate()
  try:proc.wait(timeout=3)
  except subprocess.TimeoutExpired:proc.kill();proc.wait()
  if not f.closed:f.close()
finally:
 if server.poll() is None:server.terminate()
 try:server.wait(timeout=8)
 except subprocess.TimeoutExpired:server.kill();server.wait()
 states.close();errors.close();serverlog.close()
 # Parse sampled process footprint (RSS includes shared mappings; it is not unique physical memory).
 try:
  with (root/'process.csv').open() as f:rows=list(csv.DictReader(f))
  cpu=[float(r['sampled_cpu_pct_sum']) for r in rows];rss=[int(r['rss_sum_kb']) for r in rows]
  def pct(xs,p):return round(sorted(xs)[min(len(xs)-1,int(p*(len(xs)-1)))],3) if xs else None
  summary['process_monitor']={'samples':len(rows),'cpu_pct_sampled':{'median':pct(cpu,.5),'p95':pct(cpu,.95),'p99':pct(cpu,.99),'max':max(cpu) if cpu else None},
   'rss_sum_kb_sampled':{'median':pct(rss,.5),'p95':pct(rss,.95),'p99':pct(rss,.99),'max':max(rss) if rss else None},
   'note':'ps CPU% is sampled cumulative process CPU; summed RSS includes shared pages.'}
 except Exception as exc:summary['process_monitor_error']=repr(exc)
 summary['server_exit']=server.returncode
 summary['finished_local']=datetime.datetime.now().astimezone().isoformat()
 (root/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
if summary.get('error') or any(summary.get(k+'_exit')!=0 for k in clients):sys.exit(1)
