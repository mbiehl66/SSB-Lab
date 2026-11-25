import base64
import time
import unittest
from unittest.mock import patch
import numpy as np
from aiohttp.test_utils import TestClient,TestServer

from ssb.radio_server.controlled_pipeline import ControlledPipeline
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.capture import Capture
from ssb.radio_server.profiles import PROFILES
from ssb.radio_server.server import make_app
from ssb.radio_server.qso_bridge import QsoBridge
from ssb.radio_server.legacy import LegacyDSP
from ssb.radio_server.display import DisplayMonitor


class Engine:
    def __init__(self,engine,contest,cfg):
        self.engine=engine;self.contest=contest;self.config=cfg;self.closed=False
        self.output_meter=None;self.tracker_status=None;self.delay_ms=21.3 if contest else 42.7
        self.signal_mode=self.applied_signal_mode=cfg.get('signal_mode','ssb')
        self.vad=self.dpdf=self.analysis=None;self.active_notches=0
    def process(self,x):return x
    def reset(self):pass
    def close(self):self.closed=True


class ConfigTests(unittest.TestCase):
    def test_transaction_and_mode_isolation(self):
        p=ControlledPipeline(Receiver('af'),'normal',factory=Engine)
        old=p.legacy
        p.command(dict(type='settings',params=dict(vad_mode='qso',lufs_target=True)))
        self.assertTrue(old.closed);self.assertIn('qso',p.legacy.config)
        old=p.legacy
        with self.assertRaises(ValueError):p.command(dict(type='band',low=2900,high=1000))
        self.assertIs(p.legacy,old);self.assertFalse(old.closed)
        p.command(dict(type='listening',value='contest'))
        self.assertNotIn('qso',p.legacy.config);self.assertTrue(p.legacy.contest)
        p.command(dict(type='listening',value='casual'))
        self.assertIn('qso',p.legacy.config)
        p.command(dict(type='app_mode',value='digital'))
        self.assertNotIn('qso',p.legacy.config)
        self.assertFalse(p.legacy.config['params']['enable_nr'])
        p.command(dict(type='app_mode',value='ssb'))
        self.assertIn('qso',p.legacy.config)
        p.close()

    def test_rejected_engine_keeps_running(self):
        def factory(engine,contest,cfg):
            if engine=='dpdfnet':raise RuntimeError('missing model')
            return Engine(engine,contest,cfg)
        p=ControlledPipeline(Receiver('af'),'normal',factory=factory)
        old=p.legacy
        with self.assertRaises(RuntimeError):p.command(dict(type='engine',value='dpdfnet'))
        self.assertIs(p.legacy,old);self.assertEqual(p.snapshot()['generation'],0)
        p.command(dict(type='settings',params=dict(notch_manual=True,notch_frequency=1234)))
        self.assertEqual(p.legacy.config['notches'][0]['freq'],1234)
        p.close()

    def test_display(self):
        m=DisplayMonitor()
        try:
            for i in range(40):m.submit(np.ones(256,dtype='<f4')*.01,np.ones(256,dtype='<f4')*.005)
            end=time.monotonic()+1
            while not m.snapshot() and time.monotonic()<end:time.sleep(.01)
            d=m.snapshot();self.assertEqual(len(d['raw']),160)
            self.assertAlmostEqual(d['input_db'],-40.,places=3)
            self.assertAlmostEqual(d['output_db'],-46.0206,places=3)
        finally:m.close()


class FakeModel:
    def __init__(self):self.seq=0
    def process(self,x):
        frames=[dict(sequence=i,rawPower=.001,audiblePower=.001,dpdfPower=.001,cfVad=.8,dpdfVad=.8) for i in range(self.seq,self.seq+5)]
        self.seq+=5
        return dict(frames=frames)

class EvidenceTests(unittest.TestCase):
    def test_index_and_gap(self):
        q=QsoBridge({},factory=FakeModel)
        try:
            q.prepare(dict(op='init',config={}))
            packet=dict(sequence=0,pcm=base64.b64encode(np.zeros(9600,dtype='<f4').tobytes()).decode())
            q.receive(dict(qso_packets=[packet]))
            end=time.monotonic()+1
            while q.worker.state()['completed']<1 and time.monotonic()<end:time.sleep(.01)
            result=q.prepare(dict(op='audio',signal_mode='ssb'))
            self.assertEqual([x['sequence'] for x in result['qso_evidence']],list(range(5)))
            q.receive(dict(qso_packets=[dict(packet,sequence=2)]))
            self.assertTrue(q.prepare(dict(op='audio',signal_mode='ssb'))['qso_failed'])
            q.prepare(dict(op='reset',signal_mode='digital'))
            self.assertFalse(q.failed)
            self.assertNotIn('qso_evidence',q.prepare(dict(op='audio',signal_mode='digital')))
        finally:q.close()

    def test_real_node_output_delay(self):
        with patch('ssb.radio_server.qso_bridge.QsoBridge',lambda cfg:QsoBridge(cfg,factory=FakeModel)):
            d=LegacyDSP('front',False,dict(qso={},params=dict(enable_blanker=False,enable_bandpass=False,enable_notch=False),
                                            output=dict(match=False,lufsTarget=False,finalBandLimit=False)))
            try:
                x=np.zeros(65536,dtype='<f4');x[100]=.2
                out=[]
                for offset in range(0,len(x),256):
                    out.append(d.process(x[offset:offset+256]))
                    time.sleep(.0005)
                y=np.concatenate(out)
                self.assertEqual(int(np.argmax(abs(y))),62500)
                self.assertAlmostEqual(float(y[62500]),.2,places=5)
                self.assertGreater(d.qso_bridge.worker.state()['completed'],0)
                self.assertEqual(d.delay_ms,1300)
            finally:d.close()
        with self.assertRaises(ValueError):LegacyDSP('front',True,dict(qso={}))


class DigitalStub:
    status='stopped';mode='cw_deepcw';seq=0
    def stop(self):self.status='stopped'
    def start_stream(self,mode,*args,**kwargs):self.mode=mode;self.status='running'
    def text_since(self,since):return []
    def channels(self):return []
    def stream_state(self):return dict(status=self.status,mode=self.mode,text_seq=self.seq)
    def feed(self,x):pass

class ConsoleTest(unittest.IsolatedAsyncioTestCase):
    async def test_console_and_commands(self):
        receiver=ControlledPipeline(Receiver('af'),'normal',factory=Engine)
        dec=DigitalStub()
        with patch.object(Capture,'start',lambda self,device:None):
            async with TestClient(TestServer(make_app(PROFILES['normal'],0,None,receiver=receiver,digital_session=dec,thin_ui=True))) as c:
                page=await (await c.get('/console')).text()
                self.assertIn('/thin_client.js',page)
                self.assertIn('id="band_low"',page)
                self.assertIn('Receiver DSP belongs to the radio server',page)
                self.assertEqual((await c.get('/thin_client.js')).status,200)
                self.assertEqual((await c.get('/live_worklet.js')).status,404)
                state=await (await c.get('/api/remote/state')).json()
                self.assertEqual(state['state']['appMode'],'ssb')
                r=await c.post('/api/remote/command',json=dict(type='band',low=400,high=2700))
                self.assertEqual(r.status,200)
                r=await c.post('/api/remote/command',json=dict(type='app_mode',value='digital',mode='cw_deepcw_multi'))
                self.assertEqual(r.status,200);self.assertEqual(dec.status,'running')
                self.assertEqual((await c.post('/api/remote/command',json=dict(type='app_mode',value='ssb'))).status,200)
                self.assertEqual(dec.status,'stopped')
                self.assertEqual((await c.post('/api/digital/tx',json={})).status,409)
                self.assertEqual((await c.post('/api/rig/set',json=dict(hz=14074000))).status,403)

if __name__=='__main__':unittest.main()
