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
            return {'source':'ci-v','tx':None if self.unknown else bool(self.tx_after is not None and self.active and self.checks>=self.tx_after),'s':3}
        if path=='/api/rig/set': self.hz=body['hz']; return {'hz':self.hz}
        if path=='/api/rig/mode':
            if body: self.mode=body['mode']; self.filt=body['filter']
            return {'mode':self.mode,'filter':self.filt}
        if path=='/api/rig/rx-controls': return {'squelch':0,'preamp':0,'att':False}
        if path=='/api/if/carrier': return {'hz':12000,'manual':False}
        if path=='/api/audio/status': return {'running':False}
        if path=='/api/status': return {'busy':False,'recording':{'active':self.active,'clipping':False,'dropped_frames':0,'warning':''}}
        if path=='/api/devices': return {'devices':[{'id':3,'name':'USB Audio CODEC','inputs':1,'rate':48000}]}
        if path=='/api/record/start':
            self.active=True
            self.raw=self.folder/'source.wav'; self.af=self.folder/'af.wav'
            for p,rate in ((self.raw,48000),(self.af,16000)):
                with wave.open(str(p),'wb') as f:
                    f.setparams((1,2,rate,0,'NONE','not compressed')); f.writeframes(array.array('h',[1000,-1000]* (rate*5//2)).tobytes())
            return {'file':str(self.raw)}
        if path=='/api/record/stop': self.active=False; return {'raw_file':str(self.raw),'file':str(self.af),'status':'','dropped_frames':0,'input_type':'AF','input_uncertain':False}
        raise AssertionError(path)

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
            with patch.object(c.time,'monotonic',lambda:clock[0]),patch.object(c.time,'sleep',sleep),contextlib.redirect_stdout(io.StringIO()):
                if tx:
                    with self.assertRaises(c.Abort): c.record_one(api,row,dev,sess,{'operator_settings':'test'},1,2)
                else: c.record_one(api,row,dev,sess,{'operator_settings':'test'},1,2)
            meta=json.loads((sess/'manifest.jsonl').read_text())
            self.assertEqual(meta['state'],'failed' if tx else 'captured_unreviewed'); self.assertFalse(meta['noise_only_verified']); self.assertFalse(api.active)
            self.assertEqual([p for p,b in api.calls if b is not None],['/api/rig/set','/api/rig/mode','/api/record/start','/api/record/stop'])
            self.assertEqual(meta['raw_quality']['rate_hz'],48000)
    def test_capture(self): self.run_case()
    def test_tx_during_capture(self): self.run_case(tx=True)
if __name__=='__main__': unittest.main()
