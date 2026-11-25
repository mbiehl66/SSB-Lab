#!/usr/bin/env python3
"""Receive-only mix: fast/slow/reconnecting clients, scope, playback, bounded CPU load."""
import argparse,csv,datetime,json,os,pathlib,subprocess,sys,time,urllib.request
p=argparse.ArgumentParser();p.add_argument('--name',default='normal_25_50_local_stress');p.add_argument('--seconds',type=int,default=60);p.add_argument('--app',default='app/SSB_Speech_Lab_v4_2_0');p.add_argument('--config',default='experiments/radio-server-mac-continuity-20261124/configs/normal_25_50.json');p.add_argument('--out',required=True);a=p.parse_args()
root=pathlib.Path(a.out);root.mkdir(parents=True,exist_ok=True);app=pathlib.Path(a.app).resolve();project=pathlib.Path.cwd();py=sys.executable;env=os.environ.copy();env.pop('SSB_RADIO_TOKEN',None)
req={'name':a.name,'requested_seconds':a.seconds,'input_mode':'12kHz IF','input_device':5,'output_device':8,'transport_age_ms':50,'dsp_backlog_ms':120,'config':str(pathlib.Path(a.config).resolve()),'serial':'/dev/cu.usbserial-113110','tune_enabled':False,'ptt_enabled':False,'synthetic_client_pause_ms':150,'synthetic_cpu_duty_cycle':.25,'network':'localhost simulation; no LAN client measured','started_local':datetime.datetime.now().astimezone().isoformat()};(root/'request.json').write_text(json.dumps(req,indent=2)+'\n')
server_args=[py,'-m','ssb.radio_server.server','--device','5','--input','if','--carrier','12000','--sideband','usb','--mode','normal','--block','512','--legacy-dsp','dpdfnet','--dsp-settings',req['config'],'--transport-age-ms','50','--dsp-backlog-ms','120','--serial',req['serial']]
serverlog=(root/'server.log').open('w');server=subprocess.Popen(server_args,cwd=app,env=env,stdout=serverlog,stderr=subprocess.STDOUT);base='http://127.0.0.1:8765';statefile=(root/'state.jsonl').open('w');errfile=(root/'state-errors.jsonl').open('w');clients={};summary={**req,'server_pid':server.pid}
def state():
 with urllib.request.urlopen(base+'/v1/state',timeout=1) as r:return json.load(r)
try:
 deadline=time.monotonic()+45
 while time.monotonic()<deadline:
  if server.poll() is not None:raise RuntimeError('server exited '+str(server.returncode))
  try:initial=state();break
  except Exception:time.sleep(.25)
 else:raise RuntimeError('server not ready')
 summary['initial_state']=initial
 commands={
  'raw_fast':[py,'-m','ssb.radio_server.probe',base,'--same-host','--seconds',str(a.seconds),'--stream','raw'],
  'processed_fast':[py,'-m','ssb.radio_server.probe',base,'--same-host','--seconds',str(a.seconds),'--stream','processed'],
  'playback':[py,'-m','ssb.radio_server.listen',base,'--device','8','--seconds',str(a.seconds)],
  'slow_client':[py,str(project/'experiments/radio-server-mac-continuity-20261124/client_jitter.py'),'--url',base,'--seconds',str(a.seconds),'--pause-ms','150','--period-ms','1000','--out',str(root/'slow-client.json')],
  'reconnect_client':[py,str(project/'experiments/radio-server-mac-continuity-20261124/reconnect_client.py'),'--url',base,'--cycles','4','--connected-s','12','--pause-s','3','--out',str(root/'reconnect-client.json')],
  'scope_poll':[py,str(project/'experiments/radio-server-mac-continuity-20261124/scope_poll.py'),'--url',base,'--seconds',str(a.seconds),'--out',str(root/'scope-poll.json')],
  'cpu_contention':[py,str(project/'experiments/radio-server-mac-continuity-20261124/cpu_contention.py'),'--seconds',str(a.seconds),'--duty-cycle','.25','--period-ms','100']}
 for name,cmd in commands.items():
  f=(root/(name+'.log')).open('w');proc=subprocess.Popen(cmd,cwd=app if name in ('raw_fast','processed_fast','playback') else project,env=env,stdout=f,stderr=subprocess.STDOUT);clients[name]=(proc,f)
 start=time.monotonic();deadline=start+a.seconds;next_poll=start;proc_rows=[]
 with (root/'process.csv').open('w',newline='') as pf:
  w=csv.writer(pf);w.writerow(['elapsed_s','cpu_pct_sum','rss_sum_kb'])
  while time.monotonic()<deadline and any(proc.poll() is None for proc,_ in clients.values()):
   now=time.monotonic()
   if now>=next_poll:
    try:statefile.write(json.dumps({'elapsed_s':round(now-start,3),'state':state()},separators=(',',':'))+'\n');statefile.flush()
    except Exception as e:errfile.write(json.dumps({'error':repr(e)})+'\n');errfile.flush()
    try:
     out=subprocess.check_output(['/bin/ps','-A','-o','pid=,ppid=,%cpu=,rss='],text=True);rows=[]
     for line in out.splitlines():
      q=line.split()
      if len(q)==4:
       try:rows.append((int(q[0]),int(q[1]),float(q[2]),int(q[3])))
       except ValueError:pass
     descendants={server.pid};changed=True
     while changed:
      changed=False
      for pid,ppid,_,_ in rows:
       if ppid in descendants and pid not in descendants:descendants.add(pid);changed=True
     tree=[x for x in rows if x[0] in descendants]
     w.writerow([round(now-start,2),sum(x[2] for x in tree),sum(x[3] for x in tree)]);pf.flush()
    except Exception as e:errfile.write(json.dumps({'ps_error':repr(e)})+'\n')
    next_poll=now+1
   if server.poll() is not None:break
   time.sleep(.1)
 for name,(proc,f) in clients.items():
  try:summary[name+'_exit']=proc.wait(timeout=25)
  except subprocess.TimeoutExpired:proc.terminate();summary[name+'_exit']='timeout'
  f.close()
 summary['elapsed_s']=round(time.monotonic()-start,3)
 try:summary['final_state']=state()
 except Exception as e:summary['final_state_error']=repr(e)
except Exception as e:
 summary['error']=repr(e)
finally:
 for proc,f in clients.values():
  if proc.poll() is None:proc.terminate()
  try:proc.wait(timeout=4)
  except subprocess.TimeoutExpired:proc.kill();proc.wait()
  if not f.closed:f.close()
 if server.poll() is None:server.terminate()
 try:server.wait(timeout=8)
 except subprocess.TimeoutExpired:server.kill();server.wait()
 statefile.close();errfile.close();serverlog.close();summary['server_exit']=server.returncode;summary['finished_local']=datetime.datetime.now().astimezone().isoformat();(root/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k not in ('initial_state','final_state')},indent=2))
if summary.get('error'):sys.exit(1)
