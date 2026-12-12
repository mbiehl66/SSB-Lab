#!/usr/bin/env python3
"""Receive-only IC-7300 recording batch via the running SSB Speech Lab app.
No serial access, PTT, tuner, power, output-audio or transmit endpoints.
"""
import argparse, array, csv, datetime as dt, hashlib, http.client, json, math
import os, shutil, signal, sys, time, uuid, wave
from pathlib import Path
from urllib.parse import urlsplit

VERSION = '1.0.0'
GET = frozenset(('/api/version','/api/rig','/api/rig/mode','/api/rig/meter',
                 '/api/rig/rx-controls','/api/voice/status','/api/digital/rx-status',
                 '/api/status','/api/devices','/api/audio/status','/api/app/timeout','/api/if/carrier'))
POST = frozenset(('/api/rig/set','/api/rig/mode','/api/record/start','/api/record/stop'))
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
            if path=='/api/record/start' and (set(body)!={'device'} or type(body['device']) is not int or body['device']<0): raise Abort('Invalid input device')
            if path=='/api/record/stop' and body!={}: raise Abort('Unexpected stop payload')
        conn=http.client.HTTPConnection(self.host,self.port,timeout=150 if path=='/api/record/stop' else 12)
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

def select_device(api,requested):
    ds=api.call('/api/devices').get('devices',[])
    if requested is None:
        matches=[d for d in ds if 'usb audio codec' in str(d.get('name','')).lower()]
        if len(matches)==1: return matches[0]
        raise Abort('Cannot uniquely identify USB Audio CODEC. Use --list-devices, then --device ID. Never defaults to the microphone.')
    matches=[d for d in ds if d.get('id')==requested]
    if len(matches)!=1: raise Abort('Selected input device not found')
    if 'usb audio codec' not in str(matches[0].get('name','')).lower(): raise Abort('Selected device is not named USB Audio CODEC. Use the IC-7300 USB input; no microphone capture.')
    return matches[0]

def record_one(api,row,dev,session,info,index,settle):
    hz=row['frequency_hz']; mode=row['mode']; filt=row['filter']
    stem=f'{index:03d}_{stamp()}_IC7300_{row["band"]}_{hz}Hz_{mode.upper()}_FIL{filt}_UNREVIEWED'
    meta=dict(schema='ssb-hf-rx-1',collector_version=VERSION,**row,sequence=index,device=dev,
              app=info,classification='unreviewed',noise_only_verified=False,operator_settings=info['operator_settings'],state='started')
    side=session/(stem+'.json'); write_json(side,meta)
    active=False; start_attempted=False; source=None; result=None; failure=None
    try:
        rx_guard(api)
        # Tune frequency first because band changes can recall a different mode/filter.
        api.call('/api/rig/set',{'hz':hz}); rx_guard(api)
        api.call('/api/rig/mode',{'mode':mode,'filter':filt}); time.sleep(settle)
        rig,meter,m=verify(api,hz,mode,filt)
        meta.update(rig_before=rig,mode_before=m,rx_controls=api.call('/api/rig/rx-controls'),meter_before=meter,if_carrier=api.call('/api/if/carrier'))
        if meta['rx_controls'].get('squelch')!=0: raise Abort('Open the radio squelch fully (readback must be 0).')
        st=api.call('/api/status')
        if st.get('busy') is not False or st.get('recording',{}).get('active') is not False: raise Abort('Speech Lab processing or another recording is active')
        if api.call('/api/audio/status').get('running') is not False: raise Abort('Live audio capture restarted; stop live listening before recording')
        current=select_device(api,dev['id'])
        if current['name']!=dev['name']: raise Abort('USB input changed')
        rx_guard(api); meta['started_utc']=utc(); start_attempted=True
        start=api.call('/api/record/start',{'device':dev['id']}); active=True
        source=start.get('file'); meta['source_original']=source; write_json(side,meta)
        deadline=time.monotonic()+row['seconds']; samples=[]; next_check=time.monotonic()
        while time.monotonic()<deadline:
            time.sleep(max(0,min(.25,deadline-time.monotonic())))
            if time.monotonic()>=next_check:
                rig,meter,m=verify(api,hz,mode,filt); st=api.call('/api/status').get('recording',{})
                if st.get('active') is not True: raise Abort('Recorder stopped unexpectedly')
                if st.get('clipping') or st.get('dropped_frames',0) or st.get('warning'): raise Abort('Capture clipping/dropout/warning: '+str(st))
                samples.append(dict(utc=utc(),meter=meter,recording=st)); meta['checks']=samples
                next_check=time.monotonic()+2
        verify(api,hz,mode,filt)
    except (Exception,KeyboardInterrupt) as e:
        failure=str(e) or type(e).__name__
    finally:
        if active or start_attempted:
            try:
                # An ambiguous start response might have started the recorder.
                # This endpoint stops audio capture only; it has no CAT/TX action.
                result=api.call('/api/record/stop',{}); active=False
                meta['stop_response']=result
            except Exception as e:
                failure=(failure+'; ' if failure else '')+'Recorder stop/conversion failed: '+str(e)
        meta['ended_utc']=utc()
        if result:
            source=result.get('raw_file') or source
        if source:
            try:
                src=Path(source); dst=session/(stem+'_RAW48.wav')
                shutil.copy2(src,dst); meta['raw_file']=dst.name; meta['raw_quality']=inspect_wav(dst)
                if meta['raw_quality']['rate_hz']!=48000 or meta['raw_quality']['duration_s']<row['seconds']-.5 or meta['raw_quality']['clipped_samples']>0 or meta['raw_quality']['rms_dbfs']<-75: raise Abort('Raw WAV quality check failed; file preserved')
            except Exception as e: failure=(failure+'; ' if failure else '')+str(e)
        if result:
            try:
                af=Path(result['file']); dst=session/(stem+'_AF16.wav'); shutil.copy2(af,dst); meta['af_file']=dst.name; meta['af_quality']=inspect_wav(dst)
                meta['detected_input_type']=result.get('input_type'); meta['input_uncertain']=result.get('input_uncertain')
                if result.get('status') or result.get('dropped_frames') or result.get('input_type')!='AF' or result.get('input_uncertain') is not False or meta['af_quality']['rate_hz']!=16000: raise Abort('AF conversion/quality/type check failed; originals preserved. Set USB output to AF.')
            except Exception as e: failure=(failure+'; ' if failure else '')+str(e)
        if not result or not source: failure=(failure+'; ' if failure else '')+'No confirmed completed raw recording'
        meta['state']='failed' if failure else 'captured_unreviewed'; meta['error']=failure
        write_json(side,meta)
        with (session/'manifest.jsonl').open('a') as f: f.write(json.dumps(meta,allow_nan=False)+'\n'); f.flush(); os.fsync(f.fileno())
    if failure: raise Abort(failure)
    print('Saved',meta['raw_file'],flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--url',default='http://127.0.0.1:50029'); p.add_argument('--plan',type=Path,default=Path(__file__).with_name('frequencies.csv')); p.add_argument('--out',type=Path,default=Path.home()/'Downloads'/'SSB_HF_Noise'); p.add_argument('--seconds',type=int); p.add_argument('--device',type=int); p.add_argument('--list-devices',action='store_true'); p.add_argument('--dry-run',action='store_true'); p.add_argument('--settle',type=float,default=3); p.add_argument('--limit',type=int); args=p.parse_args()
    api=API(args.url)
    if args.list_devices:
        print(json.dumps(api.call('/api/devices'),indent=2)); return
    rows=read_plan(args.plan,args.seconds)
    if args.limit is not None:
        if args.limit<1: raise Abort('--limit must be positive')
        rows=rows[:args.limit]
    if not 2<=args.settle<=30: raise Abort('Settling time must be 2–30 seconds')
    minutes=sum(r['seconds']+args.settle+8 for r in rows)/60
    print(f'{len(rows)} receive-only captures; estimated {minutes:.1f} min plus conversion overhead.')
    for r in rows: print(r['band'],r['frequency_hz'],r['mode'],r['seconds'],'s')
    if args.dry_run: return
    ver=api.call('/api/version'); rig,meter=rx_guard(api); dev=select_device(api,args.device)
    st=api.call('/api/status'); audio=api.call('/api/audio/status'); timeout=api.call('/api/app/timeout')
    if st.get('busy') is not False or st.get('recording',{}).get('active') is not False: raise Abort('Stop current recording/processing before running.')
    if audio.get('running') is not False: raise Abort('Stop Speech Lab live listening/capture first (avoid opening the USB device twice). Keep radio control connected.')
    if float(timeout.get('minutes') or 0)<minutes+5: raise Abort('Increase Speech Lab Auto-off time to at least '+str(math.ceil(minutes+5))+' minutes before running.')
    print('\nRadio:',rig.get('source'),rig.get('hz'),'Hz; input:',dev['name'])
    print('Set IC-7300 USB output AF (not IF); NR/NB/AN/notch/VOX OFF, DATA mode OFF; squelch fully open; FIL1 (or plan filter) ~300–3100 Hz; fixed antenna, RF/AF/USB level and AGC setting. Disable external PTT/VOX and close other rig-control/TX apps. Never touch PTT or tuner during collection.')
    print('All files are UNREVIEWED; active stations may be present. No transmission, PTT or tuner commands are sent. Physical TX from other controls cannot be prevented by this script.')
    settings=input('Describe antenna, filter edges, AGC, RF gain, USB AF level, preamp/ATT, and location/site label (stored locally): ').strip()
    if not settings: raise Abort('Receiver settings are required for metadata.')
    if input('Confirm receiver setup and RX-only operation: type RECEIVE ONLY: ').strip()!='RECEIVE ONLY': raise Abort('Not confirmed')
    # Do not restore mode/frequency automatically: avoid further CAT commands after a failed safety check.
    info=dict(version=ver.get('version'),release_build=ver.get('release_build'),release_commit=ver.get('release_commit'),operator_settings=settings,site='operator IC-7300',original_rig=rig,original_mode=api.call('/api/rig/mode'),input_kind_requested='AF')
    session=args.out.expanduser().resolve()/(stamp()+'_'+uuid.uuid4().hex[:6]); session.mkdir(parents=True,exist_ok=False)
    write_json(session/'session.json',dict(**info,started_utc=utc(),collector_version=VERSION,plan=rows,device=dev,tx_policy='No TX endpoints; confirmed RX polling; no automatic restore',status='running'))
    print('Output:',session,flush=True)
    state='complete'; error=None
    try:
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
