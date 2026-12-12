import contextlib, io, json, tempfile, unittest, wave, array
from pathlib import Path
from unittest.mock import patch
import collect_radio as c

class MockAPI:
    def __init__(self, folder, tx_after=None, unknown=False):
        self.folder=folder; self.calls=[]; self.hz=14100000; self.mode='usb'; self.filt=1; self.active=False; self.tx_after=tx_after; self.checks=0; self.unknown=unknown
    def call(self,path,body=None):
        self.calls.append((path,body))
        if path=='/api/voice/status': return dict.fromkeys(('ptt','manual','vox','vox_active','remote_keyed'),False)
        if path=='/api/digital/rx-status': return {'tx':{'active':False}}
        if path=='/api/rig': return {'available':True,'source':'ci-v','hz':self.hz}
        if path=='/api/rig/meter':
            self.checks+=1
            return {'source':'ci-v','tx':None if self.unknown else bool(self.tx_after is not None and self.checks>=self.tx_after),'s':3}
        if path=='/api/rig/set': self.hz=body['hz']; return {'hz':self.hz}
        if path=='/api/rig/mode':
            if body: self.mode=body['mode']; self.filt=body['filter']
            return {'mode':self.mode,'filter':self.filt}
        if path=='/api/rig/rx-controls': return {'squelch':0,'preamp':0,'att':False}
        if path=='/api/if/carrier': return {'hz':12000,'manual':False}
        if path=='/api/audio/status': return {'running':True,'device':3,'name':'USB Audio CODEC','rate':48000,'dropped':0}
        if path=='/api/status': return {'busy':False,'recording':{'active':self.active,'clipping':False,'dropped_frames':0,'warning':''}}
        if path=='/api/devices': return {'devices':[{'id':3,'name':'USB Audio CODEC','inputs':1,'rate':48000}]}
        raise AssertionError(path)

class FakeCapture:
    def __init__(self,api,path,seconds):
        self.api=api; self.path=path; self.target=seconds*48000; self.frames=self.target; self.error=None
        self.done=c.threading.Event()
    def start(self):
        with wave.open(str(self.path),'wb') as f:
            f.setparams((1,2,48000,0,'NONE','not compressed')); f.writeframes(array.array('h',[1000,-1000]*(self.target//2)).tobytes())
        self.done.set()
    def stop(self): pass

def fake_convert(raw,af,info):
    with wave.open(str(raw),'rb') as f: n=f.getnframes()//3
    with wave.open(str(af),'wb') as f:
        f.setparams((1,2,16000,0,'NONE','not compressed')); f.writeframes(array.array('h',[1000,-1000]*(n//2)).tobytes())
    return {'mode':'af','uncertain':False}

class TestCollector(unittest.TestCase):
    def test_plan(self): self.assertEqual(len(c.read_plan(Path(__file__).with_name('frequencies.csv'),None)),20)
    def test_block_external(self):
        with self.assertRaises(c.Abort): c.API('http://example.com')
    def test_block_tx(self):
        api=c.API('http://127.0.0.1:50029')
        for path in ('/api/voice/ptt','/api/rig/tuner','/api/digital/tx','/api/audio/output/feed'):
            with self.assertRaises(c.Abort): api.call(path,{'on':True})
        with self.assertRaises(c.Abort): api.call('/api/rig/mode',{'mode':'cw','filter':1})
        with self.assertRaises(c.Abort): api.call('/api/rig/set',{'hz':14165000,'ptt':True})
    def test_explicit_device_name(self):
        class Devices:
            def call(self,path): return {'devices':[{'id':2,'name':'IC-7300 USB Audio','inputs':1,'rate':48000},{'id':3,'name':'MacBook Pro Microphone','inputs':1,'rate':48000}]}
        with self.assertRaises(c.Abort): c.select_device(Devices(),2)
        self.assertEqual(c.select_device(Devices(),2,'IC-7300 USB Audio')['id'],2)
        with self.assertRaises(c.Abort): c.select_device(Devices(),2,'incorrect')
        with self.assertRaises(c.Abort): c.select_device(Devices(),3,'MacBook Pro Microphone')
    def test_unconfirmed(self):
        with tempfile.TemporaryDirectory() as d:
            api=MockAPI(Path(d),unknown=True)
            with self.assertRaises(c.Abort): c.rx_guard(api)
            self.assertFalse(any(body is not None for _,body in api.calls))
    def run_case(self,tx=False):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); sess=root/'session'; sess.mkdir(); api=MockAPI(root,tx_after=5 if tx else None)
            row={'band':'40m','frequency_hz':7165000,'mode':'lsb','filter':1,'seconds':5}
            dev=api.call('/api/devices')['devices'][0]
            # Advance a virtual clock to run the test without waiting.
            clock=[0.0]
            def sleep(s): clock[0]+=max(s,.001)
            with patch.object(c,'StreamCapture',FakeCapture),patch.object(c,'convert_af',fake_convert),patch.object(c.time,'monotonic',lambda:clock[0]),patch.object(c.time,'sleep',sleep),contextlib.redirect_stdout(io.StringIO()):
                if tx:
                    with self.assertRaises(c.Abort): c.record_one(api,row,dev,sess,{'operator_settings':'test'},1,2)
                else: c.record_one(api,row,dev,sess,{'operator_settings':'test'},1,2)
            meta=json.loads((sess/'manifest.jsonl').read_text())
            self.assertEqual(meta['state'],'failed' if tx else 'captured_unreviewed'); self.assertFalse(meta['noise_only_verified']); self.assertFalse(api.active)
            self.assertEqual([p for p,b in api.calls if b is not None],['/api/rig/set','/api/rig/mode'])
            if not tx: self.assertEqual(meta['raw_quality']['rate_hz'],48000)
            else: self.assertEqual(c.inspect_wav(sess/meta['raw_file'])['rate_hz'],48000)
    def test_capture(self): self.run_case()
    def test_tx_during_capture(self): self.run_case(tx=True)
class TestSurvey(unittest.TestCase):
    def test_plan_randomized(self):
        a=c.survey_plan(42,8,60); b=c.survey_plan(43,8,60)
        self.assertEqual(a,c.survey_plan(42,8,60)); self.assertNotEqual(a,b)
        self.assertEqual(len(a),5)
        for band,rows in a.items():
            self.assertEqual(len({r['frequency_hz'] for r in rows}),8)
            lo,hi,mode=c.BANDS[band]
            self.assertTrue(all(lo<=r['frequency_hz']<=hi and r['mode']==mode for r in rows))
    def test_screen_labels(self):
        self.assertEqual(c.label_screen({'v12_fraction_ge_050':.01,'v12_fraction_ge_083':0,'webrtc_speech_fraction':.02})['label'],'NOISE_CANDIDATE')
        self.assertEqual(c.label_screen({'v12_fraction_ge_050':.5,'v12_fraction_ge_083':.2,'webrtc_speech_fraction':.5})['label'],'SPEECH_CANDIDATE')
        self.assertEqual(c.label_screen({'v12_fraction_ge_050':.01,'v12_fraction_ge_083':0,'webrtc_speech_fraction':.9})['label'],'MIXED_UNCERTAIN')
        with self.assertRaises(c.Abort): c.label_screen({})
    def test_adaptive_and_recheck(self):
        with tempfile.TemporaryDirectory() as d:
            rows=c.survey_plan(2,8,60)['40m']; calls=[]
            def fake(api,row,dev,session,info,index,settle,screen):
                calls.append(row)
                # Alternating candidates on probes, full results agree.
                label=('SPEECH_CANDIDATE' if len([r for r in calls if r['capture_kind']=='probe'])%2 else 'NOISE_CANDIDATE') if row['capture_kind']=='probe' else row['probe_label']
                return {'sequence':index,'speech_screen':{'label':label,'ranking_score':.8 if label=='SPEECH_CANDIDATE' else .01}}
            with patch.object(c,'record_one',fake),contextlib.redirect_stdout(io.StringIO()):
                summary=c.survey(None,{'40m':rows},None,Path(d),{},2,None,8)
            self.assertEqual(summary['40m']['speech_candidates'],2); self.assertEqual(summary['40m']['noise_candidates'],2)
            self.assertEqual(summary['40m']['probes'],4)
    def test_fallback_does_not_invent_speech(self):
        with tempfile.TemporaryDirectory() as d:
            rows=c.survey_plan(2,8,60)['40m']
            def fake(api,row,dev,session,info,index,settle,screen):
                return {'sequence':index,'speech_screen':{'label':'NOISE_CANDIDATE','ranking_score':0.0}}
            with patch.object(c,'record_one',fake),contextlib.redirect_stdout(io.StringIO()):
                summary=c.survey(None,{'40m':rows},None,Path(d),{},2,None,8)
            self.assertEqual(summary['40m']['full_samples'],4);self.assertEqual(summary['40m']['speech_candidates'],0);self.assertEqual(summary['40m']['noise_candidates'],4)
    def test_capture_screened_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); sess=root/'session';sess.mkdir();api=MockAPI(root)
            clock=[0.0]
            def sleep(s): clock[0]+=max(s,.001)
            row={'band':'40m','frequency_hz':7165000,'mode':'lsb','filter':1,'seconds':5,'capture_kind':'probe'}
            dev=api.call('/api/devices')['devices'][0]
            with patch.object(c,'StreamCapture',FakeCapture),patch.object(c,'convert_af',fake_convert),patch.object(c.time,'monotonic',lambda:clock[0]),patch.object(c.time,'sleep',sleep),contextlib.redirect_stdout(io.StringIO()):
                meta=c.record_one(api,row,dev,sess,{'operator_settings':'test'},1,2,lambda p:{'label':'NOISE_CANDIDATE','ranking_score':0})
            self.assertTrue((sess/meta['raw_file']).is_file());self.assertIn('NOISE_CANDIDATE_PROBE',meta['raw_file']);self.assertFalse(meta['noise_only_verified']);self.assertEqual(len(list(sess.glob('*.json'))),1)
class TestSharedStream(unittest.TestCase):
    def run_stream(self,short=False):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_GET(self):
                assert self.path=='/api/audio/stream'
                self.send_response(200); self.send_header('Content-Type','application/octet-stream'); self.send_header('Transfer-Encoding','chunked'); self.end_headers()
                data=array.array('f',[.1,-.1]*512).tobytes()
                for _ in range(3 if short else 48):
                    try: self.wfile.write(('%x\r\n'%len(data)).encode()+data+b'\r\n'); self.wfile.flush()
                    except (BrokenPipeError,ConnectionResetError): return
                try: self.wfile.write(b'0\r\n\r\n')
                except (BrokenPipeError,ConnectionResetError): pass
        srv=ThreadingHTTPServer(('127.0.0.1',0),Handler); t=c.threading.Thread(target=srv.serve_forever,daemon=True);t.start()
        try:
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'raw.wav'; cap=c.StreamCapture(c.API('http://127.0.0.1:'+str(srv.server_port)),p,1); cap.start(); self.assertTrue(cap.done.wait(10));cap.stop()
                self.assertEqual(c.inspect_wav(p)['frames'],3072 if short else 48000)
                self.assertEqual(bool(cap.error),short)
        finally: srv.shutdown();srv.server_close();t.join()
    def test_full_chunked_capture(self): self.run_stream()
    def test_short_chunked_capture(self): self.run_stream(True)

if __name__=='__main__': unittest.main()
