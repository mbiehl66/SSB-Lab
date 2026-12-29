#!/usr/bin/env python3
"""Receive-only IC-7300 recording batch via the running SSB Speech Lab app.
No serial access, PTT, tuner, power, output-audio or transmit endpoints.
"""
import argparse, array, csv, datetime as dt, hashlib, http.client, json, math
import os, shutil, signal, sys, time, uuid, wave, random, subprocess, threading
from pathlib import Path
from urllib.parse import urlsplit

VERSION = '1.3.0'
GET = frozenset(('/api/version','/api/rig','/api/rig/mode','/api/rig/meter',
                 '/api/rig/rx-controls','/api/voice/status','/api/digital/rx-status',
                 '/api/status','/api/devices','/api/audio/status','/api/app/timeout','/api/if/carrier'))
POST = frozenset(('/api/rig/set','/api/rig/mode','/api/audio/start'))
BANDS = {'80m':(3500000,4000000,'lsb'), '40m':(7000000,7300000,'lsb'),
         '20m':(14000000,14350000,'usb'), '17m':(18068000,18168000,'usb'),
         '15m':(21000000,21450000,'usb'), '12m':(24890000,24990000,'usb'),
         '10m':(28000000,29700000,'usb')}

def utc(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds')
def stamp(): return dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
class Abort(RuntimeError): pass
class API:
    def __init__(self, url):
        u=urlsplit(url)
        if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1') or u.path not in ('','/') or u.query or u.fragment or u.username or u.password:
            raise Abort('Only the local HTTP Speech Lab server is allowed.')
        self.host=u.hostname; self.port=u.port or 50029
    def call(self,path,body=None):
        method='GET' if body is None else 'POST'
        if path not in (GET if body is None else POST): raise Abort('Endpoint not on RX-only allowlist: '+path)
        # Never permit arbitrary request bodies, even on permitted endpoints.
        if body is not None:
            if path=='/api/rig/set' and (set(body)!={'hz'} or type(body['hz']) is not int or not any(lo<=body['hz']<=hi for lo,hi,_ in BANDS.values())): raise Abort('Invalid RX frequency')
            if path=='/api/rig/mode' and (set(body)!={'mode','filter'} or body['mode'] not in ('usb','lsb') or body['filter'] not in (1,2,3)): raise Abort('Invalid SSB mode')
            if path=='/api/audio/start' and (set(body)!={'device','name'} or type(body['device']) is not int or body['device']<0 or not isinstance(body['name'],str) or not body['name']): raise Abort('Invalid input device')
        conn=http.client.HTTPConnection(self.host,self.port,timeout=12)
        try:
            conn.request(method,path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json','Connection':'close'})
            res=conn.getresponse(); raw=res.read(4_000_001)
            if len(raw)>4_000_000: raise Abort('Oversize API response')
            result=json.loads(raw)
            if res.status!=200 or not isinstance(result,dict) or result.get('error') and path not in ('/api/voice/status','/api/status'):
                raise Abort(f'{path}: HTTP {res.status}: {str(result)[:300]}')
            return result
        except (OSError,ValueError,http.client.HTTPException) as e: raise Abort(f'{path}: {e}') from e
        finally: conn.close()

def rx_guard(api):
    v=api.call('/api/voice/status')
    if any(v.get(k) is not False for k in ('ptt','manual','vox','vox_active','remote_keyed')): raise Abort('Voice PTT/VOX is active or unconfirmed. Disable it in Speech Lab.')
    d=api.call('/api/digital/rx-status').get('tx',{})
    if d.get('active') is not False: raise Abort('Digital TX is active or unconfirmed.')
    r=api.call('/api/rig')
    if r.get('available') is not True or r.get('source')!='ci-v': raise Abort('Native IC-7300 CI-V is required. No fallback to other controllers.')
    meter=api.call('/api/rig/meter')
    if meter.get('source')!='ci-v' or meter.get('tx') is not False: raise Abort('Radio RX status is not confirmed. Stopping without tuning.')
    return r,meter

def verify(api,hz,mode,filt):
    rig,meter=rx_guard(api); m=api.call('/api/rig/mode')
    if rig.get('hz') is None or abs(float(rig['hz'])-hz)>1: raise Abort('Reported VFO differs from requested frequency')
    if str(m.get('mode','')).lower()!=mode or m.get('filter')!=filt or m.get('cached'): raise Abort('Mode/filter readback failed or is cached')
    return rig,meter,m

def read_plan(path,seconds):
    rows=[]
    with path.open(newline='',encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            band=r['band'].strip(); hz=int(r['frequency_hz']); mode=r['mode'].strip().lower(); dur=seconds if seconds is not None else int(r['seconds']); filt=int(r.get('filter') or 1)
            if band not in BANDS: raise Abort('Unsupported band '+band)
            lo,hi,typ=BANDS[band]
            if not lo<=hz<=hi or mode!=typ or not 1<=filt<=3 or not 5<=dur<=300: raise Abort('Invalid plan row: '+str(r))
            rows.append(dict(band=band,frequency_hz=hz,mode=mode,seconds=dur,filter=filt))
    if not rows or len(rows)>200: raise Abort('Plan must contain 1–200 rows')
    return rows

def write_json(path,obj):
    tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n'); tmp.replace(path)

def inspect_wav(p):
    h=hashlib.sha256(); peak=0; squares=0; clip=0; count=0
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    with wave.open(str(p),'rb') as f:
        rate=f.getframerate(); channels=f.getnchannels(); width=f.getsampwidth(); frames=f.getnframes()
        if channels!=1 or width!=2: raise Abort('Expected 16-bit mono PCM WAV: '+str(p))
        while True:
            b=f.readframes(65536)
            if not b: break
            x=array.array('h'); x.frombytes(b)
            if sys.byteorder!='little': x.byteswap()
            count+=len(x); peak=max(peak,max(map(abs,x),default=0)); squares+=sum(v*v for v in x); clip+=sum(abs(v)>=32700 for v in x)
    if count!=frames: raise Abort('Truncated WAV: '+str(p))
    return dict(rate_hz=rate,channels=channels,pcm_bits=width*8,frames=frames,duration_s=frames/rate,peak_fullscale=peak/32768,rms_dbfs=20*math.log10(max(math.sqrt(squares/max(1,count))/32768,1e-12)),clipped_samples=clip,sha256=h.hexdigest())

def select_device(api,requested,confirmed_name=None):
    ds=api.call('/api/devices').get('devices',[])
    if requested is None:
        if confirmed_name is not None: raise Abort('--device-name requires --device ID')
        matches=[d for d in ds if 'usb audio codec' in str(d.get('name','')).lower()]
        if len(matches)==1: return matches[0]
        raise Abort('Cannot uniquely identify USB Audio CODEC. Use --list-devices, then --device ID. Never defaults to the microphone.')
    matches=[d for d in ds if d.get('id')==requested]
    if len(matches)!=1: raise Abort('Selected input device not found')
    name=str(matches[0].get('name',''))
    if any(x in name.lower() for x in ('microphone','built-in','built in','macbook','mac mini','airpods','headset','webcam','continuity camera')):
        raise Abort('Microphone or built-in input rejected; select the IC-7300 USB input.')
    if confirmed_name is not None and name!=confirmed_name:
        raise Abort('Selected device name does not match --device-name exactly.')
    if 'usb audio codec' not in name.lower() and confirmed_name is None:
        raise Abort('Selected device is not named USB Audio CODEC. If it is the IC-7300, specify --device ID --device-name "exact device name". Never select a microphone.')
    return matches[0]

def feed_state(api,dev):
    st=api.call('/api/audio/status')
    if st.get('running') is not True or st.get('device')!=dev['id'] or st.get('name')!=dev['name'] or st.get('rate')!=48000:
        raise Abort('Live USB audio feed stopped or changed; keep radio input active.')
    if type(st.get('dropped')) is not int: raise Abort('Audio drop counter unavailable')
    return st

class StreamCapture:
    """Subscribe to existing raw AF feed; never open/close the USB device."""
    def __init__(self,api,path,seconds):
        self.api=api; self.path=path; self.target=seconds*48000
        self.frames=0; self.error=None; self.done=threading.Event(); self.cancel=threading.Event()
        self.thread=threading.Thread(target=self.run,daemon=True)
    def run(self):
        conn=http.client.HTTPConnection(self.api.host,self.api.port,timeout=5)
        res=None
        try:
            with wave.open(str(self.path),'wb') as f:
                f.setparams((1,2,48000,0,'NONE','not compressed'))
                conn.request('GET','/api/audio/stream',headers={'Connection':'close'})
                res=conn.getresponse()
                if res.status!=200 or res.getheader('Content-Type')!='application/octet-stream': raise Abort('Raw audio stream unavailable')
                while self.frames<self.target and not self.cancel.is_set():
                    n=min(1024,self.target-self.frames); raw=res.read(n*4)
                    if len(raw)!=n*4: raise Abort('Audio stream ended early')
                    x=array.array('f'); x.frombytes(raw)
                    if sys.byteorder!='little': x.byteswap()
                    if any(not math.isfinite(v) for v in x): raise Abort('Nonfinite audio samples')
                    pcm=array.array('h',(max(-32768,min(32767,round(v*32768))) for v in x))
                    if sys.byteorder!='little': pcm.byteswap()
                    f.writeframes(pcm.tobytes()); self.frames+=n
        except Exception as e: self.error=str(e)
        finally:
            try:
                if res is not None: res.close()
                conn.close()
            finally: self.done.set()
    def start(self): self.thread.start()
    def stop(self):
        self.cancel.set(); self.thread.join(7)
        if self.thread.is_alive(): raise Abort('Stream reader did not close; partial file excluded')

def convert_af(raw,af,info):
    cmd=[info['python'],str(Path(__file__).with_name('convert_audio.py')),info['app_directory'],str(raw),str(af)]
    try:
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=60,check=True)
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (subprocess.SubprocessError,ValueError,OSError,IndexError) as e:
        raise Abort('AF verification/conversion failed: '+str(e)+' '+str(getattr(e,'stderr',''))[-500:]) from e

def record_one(api,row,dev,session,info,index,settle,screen=None):
    hz=row['frequency_hz']; mode=row['mode']; filt=row['filter']
    stem=f'{index:03d}_{stamp()}_IC7300_{row["band"]}_{hz}Hz_{mode.upper()}_FIL{filt}_UNREVIEWED'
    if row.get('capture_kind'): stem+='_'+row['capture_kind'].upper()
    meta=dict(schema='ssb-hf-rx-1',collector_version=VERSION,**row,sequence=index,device=dev,
              app=info,classification='unreviewed',noise_only_verified=False,operator_settings=info['operator_settings'],state='started',capture_path='shared_raw_audio_stream')
    side=session/(stem+'.json'); write_json(side,meta)
    raw=session/(stem+'_RAW48.wav'); af=session/(stem+'_AF16.wav'); cap=None; failure=None
    try:
        rx_guard(api); api.call('/api/rig/set',{'hz':hz}); rx_guard(api)
        api.call('/api/rig/mode',{'mode':mode,'filter':filt}); time.sleep(settle)
        rig,meter,m=verify(api,hz,mode,filt)
        meta.update(rig_before=rig,mode_before=m,rx_controls=api.call('/api/rig/rx-controls'),meter_before=meter,if_carrier=api.call('/api/if/carrier'))
        if meta['rx_controls'].get('squelch')!=0: raise Abort('Open radio squelch fully (readback must be 0).')
        st=api.call('/api/status')
        if st.get('busy') is not False or st.get('recording',{}).get('active') is not False: raise Abort('Another recording or processing job is active')
        select_device(api,dev['id'],dev['name']); before=feed_state(api,dev)
        rx_guard(api); meta['started_utc']=utc(); meta['raw_file']=raw.name; meta['feed_before']=before; write_json(side,meta)
        cap=StreamCapture(api,raw,row['seconds']); cap.start()
        deadline=time.monotonic()+row['seconds']+15; checks=[]
        while not cap.done.wait(2):
            if time.monotonic()>deadline: raise Abort('Audio stream failed to deliver requested samples in time')
            rig,meter,m=verify(api,hz,mode,filt); current=feed_state(api,dev)
            if current['dropped']!=before['dropped']: raise Abort('Shared audio feed dropped samples; capture excluded')
            checks.append(dict(utc=utc(),meter=meter,feed=current,frames=cap.frames)); meta['checks']=checks
        if cap.error: raise Abort(cap.error)
        if cap.frames!=cap.target: raise Abort('Incomplete capture')
        verify(api,hz,mode,filt); after=feed_state(api,dev); meta['feed_after']=after
        if after['dropped']!=before['dropped']: raise Abort('Shared audio feed dropped samples; capture excluded')
        meta['ended_utc']=utc(); meta['raw_quality']=inspect_wav(raw)
        if meta['raw_quality']['frames']!=row['seconds']*48000 or meta['raw_quality']['clipped_samples'] or meta['raw_quality']['rms_dbfs']<-75: raise Abort('Raw WAV quality check failed; file preserved')
        detection=convert_af(raw,af,info); meta.update(detected_input_type=detection['mode'].upper(),input_uncertain=detection['uncertain'])
        if detection['mode']!='af' or detection['uncertain']: raise Abort('Raw capture not confirmed AF; file preserved')
        meta['af_file']=af.name; meta['af_quality']=inspect_wav(af)
        if meta['af_quality']['rate_hz']!=16000: raise Abort('AF conversion rate incorrect')
        if screen:
            evidence=screen(raw); meta['speech_screen']=evidence; meta['classification']=evidence['label'].lower()
            newstem=stem.replace('UNREVIEWED',evidence['label'])
            for key in ('raw_file','af_file'):
                old=session/meta[key]; new=session/old.name.replace(stem,newstem,1); old.rename(new); meta[key]=new.name
            newside=session/(newstem+'.json'); side.rename(newside); side=newside
    except (Exception,KeyboardInterrupt) as e: failure=str(e) or type(e).__name__
    finally:
        if cap:
            try: cap.stop()
            except Exception as e: failure=(failure+'; ' if failure else '')+str(e)
        meta.setdefault('ended_utc',utc()); meta['state']='failed' if failure else 'captured_unreviewed'; meta['error']=failure
        write_json(side,meta)
        with (session/'manifest.jsonl').open('a') as f: f.write(json.dumps(meta,allow_nan=False)+'\n'); f.flush(); os.fsync(f.fileno())
    if failure: raise Abort(failure)
    print('Saved',meta['raw_file'],flush=True); return meta

# Receive-only survey windows: representative SSB activity regions, not claims
# of current occupancy. Randomized 5 kHz grid with a reproducible seed.
WINDOWS={'80m':(3750000,3990000),'40m':(7125000,7290000),
         '20m':(14150000,14340000),'15m':(21200000,21440000),
         '10m':(28300000,28800000)}

def survey_plan(seed, probes, seconds):
    rng=random.Random(seed); result={}
    for band,(lo,hi) in WINDOWS.items():
        pool=list(range(lo,hi+1,5000))
        # Spread over the window rather than clustering all probes.
        groups=[pool[i*len(pool)//probes:(i+1)*len(pool)//probes] for i in range(probes)]
        hz=[rng.choice(g) for g in groups]; rng.shuffle(hz)
        result[band]=[dict(band=band,frequency_hz=f,mode=BANDS[band][2],filter=1,seconds=seconds) for f in hz]
    return result

def label_screen(e):
    # Deliberately conservative and provisional. VADs can miss weak speech,
    # and electrical interference can trigger false speech detections.
    v=e.get('v12_fraction_ge_050'); h=e.get('v12_fraction_ge_083'); w=e.get('webrtc_speech_fraction')
    if v is None and w is None: raise Abort('No valid VAD evidence')
    quiet=(v is None or v<=.02) and (w is None or w<=.05)
    speech=(v is not None and h is not None and v>=.25 and h>=.12 and (w is None or w>=.15)) or (v is None and w>=.40)
    e['label']='NOISE_CANDIDATE' if quiet else 'SPEECH_CANDIDATE' if speech else 'MIXED_UNCERTAIN'
    e['ranking_score']=float(v if v is not None else w)
    return e

class Screener:
    def __init__(self,ver):
        self.python=Path(ver.get('python') or '')
        self.app=Path(ver.get('app_directory') or '')
        if not self.python.is_absolute() or not self.python.is_file() or not self.app.is_absolute() or not (self.app/'ssb').is_dir():
            raise Abort('Cannot locate installed Speech Lab Python/app for VAD screening')
        self.info=self.run('--check')
        print('Speech screening:',self.info,flush=True)
    def run(self,path):
        try:
            r=subprocess.run([str(self.python),str(Path(__file__).with_name('screen_audio.py')),str(self.app),str(path)],capture_output=True,text=True,timeout=180,check=True)
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (subprocess.SubprocessError,ValueError,OSError,IndexError) as exc:
            raise Abort('App VAD screening unavailable: '+str(exc)+' '+str(getattr(exc,'stderr',''))[-600:]) from exc
    def __call__(self,path): return label_screen(self.run(path))

def survey(api,plans,dev,session,info,settle,screen,probe_seconds,limit=None):
    index=0; full_count=0; stats={}
    for band,rows in plans.items():
        if limit is not None and full_count>=limit: break
        quotas={'SPEECH_CANDIDATE':0,'NOISE_CANDIDATE':0}; target=2
        available=[]; used=set(); full=[]
        for row in rows:
            if len(full)>=4 or (limit is not None and full_count>=limit): break
            index+=1; print(f'Probe {band} {row["frequency_hz"]/1000:.1f} kHz',flush=True)
            probe=record_one(api,dict(row,seconds=probe_seconds,capture_kind='probe'),dev,session,info,index,settle,screen)
            ev=probe['speech_screen']; available.append((row,probe))
            label=ev['label']
            if label not in quotas or quotas[label]>=target: continue
            index+=1; print('Promoting',label,'to full recording',flush=True)
            m=record_one(api,dict(row,capture_kind='sample',probe_sequence=probe['sequence'],probe_label=label),dev,session,info,index,settle,screen)
            used.add(row['frequency_hz']); full.append(m); full_count+=1
            actual=m['speech_screen']['label']
            if actual in quotas: quotas[actual]+=1
        # If no strong candidate appeared, retain ranked contrasting samples.
        # The actual full recording is re-screened; do not label by probe alone.
        while len(full)<4 and (limit is None or full_count<limit):
            left=[(r,p) for r,p in available if r['frequency_hz'] not in used]
            if not left: break
            want='NOISE_CANDIDATE' if quotas['NOISE_CANDIDATE']<=quotas['SPEECH_CANDIDATE'] else 'SPEECH_CANDIDATE'
            sign=1 if want=='NOISE_CANDIDATE' else -1
            row,probe=min(left,key=lambda t:sign*t[1]['speech_screen']['ranking_score'])
            index+=1; print('Fallback ranked sample',band,row['frequency_hz'],flush=True)
            m=record_one(api,dict(row,capture_kind='sample',probe_sequence=probe['sequence'],probe_label=probe['speech_screen']['label']),dev,session,info,index,settle,screen)
            used.add(row['frequency_hz']); full.append(m); full_count+=1
            actual=m['speech_screen']['label']
            if actual in quotas: quotas[actual]+=1
        stats[band]={'probes':len(available),'full_samples':len(full),'speech_candidates':quotas['SPEECH_CANDIDATE'],'noise_candidates':quotas['NOISE_CANDIDATE'],'mixed_uncertain':len(full)-sum(quotas.values())}
        write_json(session/'survey_summary.json',stats)
    return stats

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--url',default='http://127.0.0.1:50029'); p.add_argument('--plan',type=Path,help='Optional fixed frequency CSV instead of adaptive survey'); p.add_argument('--out',type=Path,default=Path.home()/'Downloads'/'SSB_HF_Noise'); p.add_argument('--seconds',type=int); p.add_argument('--device',type=int,default=5); p.add_argument('--device-name',help='Exact name of explicitly identified IC-7300 input (requires --device)'); p.add_argument('--list-devices',action='store_true'); p.add_argument('--dry-run',action='store_true'); p.add_argument('--settle',type=float,default=3); p.add_argument('--limit',type=int,help='Maximum number of full samples'); p.add_argument('--seed',type=int); p.add_argument('--probes',type=int,default=8); p.add_argument('--probe-seconds',type=int,default=8); args=p.parse_args()
    api=API(args.url)
    if args.list_devices:
        print(json.dumps(api.call('/api/devices'),indent=2)); return
    if args.limit is not None and args.limit<1: raise Abort('--limit must be positive')
    if not 2<=args.settle<=30: raise Abort('Settling time must be 2–30 seconds')
    if not 4<=args.probes<=16 or not 5<=args.probe_seconds<=30: raise Abort('Use 4–16 probes per band, 5–30 seconds each')
    seconds=args.seconds if args.seconds is not None else 60
    if not 5<=seconds<=300: raise Abort('Sample duration must be 5–300 seconds')
    seed=args.seed if args.seed is not None else int.from_bytes(os.urandom(4),'big')
    plans=None
    if args.plan:
        rows=read_plan(args.plan,args.seconds)[:args.limit]
        minutes=sum(r['seconds']+args.settle+8 for r in rows)/60
        print(f'{len(rows)} fixed-plan receive-only captures; estimated {minutes:.1f} min plus overhead.')
    else:
        plans=survey_plan(seed,args.probes,seconds); rows=[r for rs in plans.values() for r in rs]
        count=min(20,args.limit or 20)
        minutes=(len(rows)*(args.probe_seconds+args.settle+8)+count*(seconds+args.settle+8))/60
        print(f'Adaptive RX survey: up to {len(rows)} probes, {count} full samples, seed={seed}. Budget {minutes:.1f} min plus screening/conversion overhead.')
    for r in rows: print(r['band'],r['frequency_hz'],r['mode'],r['seconds'],'s full sample')
    if args.dry_run: return
    ver=api.call('/api/version'); rig,meter=rx_guard(api); dev=select_device(api,args.device,args.device_name)
    st=api.call('/api/status'); audio=api.call('/api/audio/status'); timeout=api.call('/api/app/timeout')
    if st.get('busy') is not False or st.get('recording',{}).get('active') is not False: raise Abort('Stop current recording/processing before running.')
    if audio.get('running') not in (True,False): raise Abort('Live audio state unconfirmed')
    if audio.get('running'): feed_state(api,dev); print('Using the existing live USB audio feed.')
    # Versions without Auto-off report no limit (null).
    if timeout.get('minutes','missing') is not None and float(timeout.get('minutes') or 0)<minutes+5: raise Abort('Increase Speech Lab Auto-off time to at least '+str(math.ceil(minutes+5))+' minutes before running.')
    print('\nRadio:',rig.get('source'),rig.get('hz'),'Hz; input:',dev['name'])
    print('Set IC-7300 USB output AF (not IF); NR/NB/AN/notch/VOX OFF, DATA mode OFF; squelch fully open; FIL1 (or plan filter) ~300–3100 Hz; fixed antenna, RF/AF/USB level and AGC setting. Disable external PTT/VOX and close other rig-control/TX apps. Never touch PTT or tuner during collection.')
    print('All labels are provisional speech/noise candidates; active stations may be present. No transmission, PTT or tuner commands are sent. Physical TX from other controls cannot be prevented by this script.')
    settings=input('Describe antenna, filter edges, AGC, RF gain, USB AF level, preamp/ATT, and location/site label (stored locally): ').strip()
    if not settings: raise Abort('Receiver settings are required for metadata.')
    screen=Screener(ver) if plans is not None else None
    rx_guard(api)
    if api.call('/api/audio/status').get('running') is False:
        api.call('/api/audio/start',{'device':dev['id'],'name':dev['name']})
    feed_state(api,dev)
    # Do not restore mode/frequency automatically: avoid further CAT commands after a failed safety check.
    info=dict(python=ver.get('python'),app_directory=ver.get('app_directory'),version=ver.get('version'),release_build=ver.get('release_build'),release_commit=ver.get('release_commit'),operator_settings=settings,site='operator IC-7300',original_rig=rig,original_mode=api.call('/api/rig/mode'),input_kind_requested='AF',survey_seed=seed if plans is not None else None,screening=screen.info if screen else None,probe_seconds=args.probe_seconds if plans is not None else None)
    session=args.out.expanduser().resolve()/(stamp()+'_'+uuid.uuid4().hex[:6]); session.mkdir(parents=True,exist_ok=False)
    write_json(session/'session.json',dict(**info,started_utc=utc(),collector_version=VERSION,plan=rows,device=dev,tx_policy='No TX endpoints; confirmed RX polling; no automatic restore',status='running'))
    print('Output:',session,flush=True)
    state='complete'; error=None
    try:
        if plans is not None:
            survey(api,plans,dev,session,info,args.settle,screen,args.probe_seconds,args.limit)
        else:
            for i,r in enumerate(rows,1):
                print(f'[{i}/{len(rows)}] {r["band"]} {r["frequency_hz"]/1000:.1f} kHz {r["mode"].upper()}',flush=True)
                record_one(api,r,dev,session,info,i,args.settle)
    except (Exception,KeyboardInterrupt) as e: state='aborted'; error=str(e) or type(e).__name__; raise
    finally:
        write_json(session/'session.json',dict(**info,started_utc=json.loads((session/'session.json').read_text())['started_utc'],ended_utc=utc(),collector_version=VERSION,plan=rows,device=dev,status=state,error=error,tx_policy='No TX endpoints; confirmed RX polling; no automatic restore'))
        print('Session saved:',session,flush=True)
    print('Done. Radio remains at last selected frequency. Review recordings before labeling noise-only.')

if __name__=='__main__':
    # SIGTERM is handled like Ctrl-C so the current recording is finalized.
    signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try: main()
    except (Abort,KeyboardInterrupt,OSError,ValueError) as e: print('STOP:',str(e) or type(e).__name__,file=sys.stderr); sys.exit(1)
