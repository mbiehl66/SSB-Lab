import sys, tempfile, threading, time, unittest, wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from ssb.audio import feed, recorder, rx_output
from ssb.audio.pa_lifecycle import PA_LOCK, USB_CODEC

class FakeStream:
    def __init__(self, owner, **kwargs):
        self.owner=owner; self.callback=kwargs['callback']; self.closed=False
    def push(self, val=.1):
        self.callback(np.full((1024,1),val,np.float32),1024,None,None)
    def start(self): self.owner.opens+=1; self.push()
    def abort(self):
        # Simulate PortAudio waiting on a callback. The feed lock must be free.
        t=threading.Thread(target=self.push,daemon=True); t.start(); t.join(.5)
        if t.is_alive(): raise AssertionError('callback deadlocked during native abort')
    def stop(self): self.abort()
    def close(self): self.closed=True; self.owner.closes+=1
class FakeSD:
    _StreamBase=FakeStream
    def __init__(self): self.opens=self.closes=self.refreshes=0; self.shift=0; self.default=SimpleNamespace(device=[0,1])
    def query_devices(self, dev=None, kind=None):
        ds=[{'name':'USB Audio CODEC','max_input_channels':2,'max_output_channels':2,'default_samplerate':48000}, {'name':'Other input','max_input_channels':1,'max_output_channels':0,'default_samplerate':48000}, {'name':'MacBook Pro Speakers','max_input_channels':0,'max_output_channels':2,'default_samplerate':48000}]
        ds=[{'name':'New device','max_input_channels':1,'max_output_channels':0,'default_samplerate':48000}]*self.shift+ds
        return ds if dev is None else ds[dev]
    def InputStream(self, **kw): return FakeStream(self,**kw)
    def OutputStream(self, **kw): return FakeStream(self,**kw)
    def check_output_settings(self,**kw): raise AssertionError('unnecessary native output probe')
    def check_input_settings(self,**kw): raise AssertionError('unnecessary native input probe')
    def _initialize(self): self.refreshes+=1; self.shift=1  # a device appeared first in the list
    def _terminate(self):
        if self.opens!=self.closes: raise AssertionError('unsafe PortAudio termination with an open stream')

class Tests(unittest.TestCase):
    def setUp(self):
        self.sd=FakeSD(); self.a=feed.AudioFeed(); self.rec=recorder.Recorder()
        self.p=patch.dict(sys.modules,{'sounddevice':self.sd}); self.p.start()
        self.f=patch.object(feed,'AUDIO',self.a); self.f.start()
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'capture.wav'
    def tearDown(self):
        if self.rec.status()['active']: self.rec.stop()
        self.a.stop(force=True);self.f.stop();self.p.stop();self.tmp.cleanup()
    def test_stop_callback_no_deadlock(self):
        self.a.start(0); self.a.stop(); self.assertEqual(self.sd.closes,1)
    def test_reset_finds_new_devices_and_reopens_by_name(self):
        self.a.start(0); _,q=self.a.subscribe();self.a.reset();self.assertTrue(q.ended);self.assertTrue(self.a.running);self.assertEqual(self.sd.opens,2)
        self.assertEqual((self.sd.refreshes,self.a.device,self.a.name),(1,1,'USB Audio CODEC'))
    def test_reset_refused_while_other_audio_is_open(self):
        self.a.start(0);out=rx_output.ReceiverOutputs();out.configure('MacBook Pro Speakers')
        with self.assertRaisesRegex(RuntimeError,'in use'):self.a.reset()
        self.assertTrue(self.a.running);self.assertEqual(self.sd.refreshes,0)
        out.stop();self.a.reset();self.assertEqual(self.sd.refreshes,1)
    def test_named_input_is_never_replaced_by_the_microphone(self):
        # macOS reports a trailing space, which browsers remove.
        devices=[{'name':'Built-in Microphone','max_input_channels':1,'max_output_channels':0,'default_samplerate':48000},
                 {'name':'USB Audio CODEC ','max_input_channels':2,'max_output_channels':0,'default_samplerate':48000}]
        with patch.object(self.sd,'query_devices',lambda dev=None,kind=None:devices if dev is None else devices[dev]):
            self.a.start(1,'USB Audio CODEC');self.assertEqual((self.a.device,self.a.name),(1,'USB Audio CODEC '))
            self.a.start(None,'USB Audio CODEC',strict_name=True);self.assertEqual(self.a.device,1)
            self.a.start(0,'USB Audio CODEC');self.assertEqual(self.a.device,1)
            self.a.stop()
            with self.assertRaisesRegex(RuntimeError,'unavailable'):self.a.start(1,'IC-7300')
            self.assertFalse(self.a.running)
    def test_codec_name_spacing(self):
        for name in ('USB Audio CODEC','USB AUDIO  CODEC','USB Audio CODEC '):self.assertRegex(name,USB_CODEC)
        self.assertNotRegex('USB Audio Device',USB_CODEC)
    def test_reuse_same_stream(self):
        self.a.start(0);self.a.start(0);self.assertEqual(self.sd.opens,1)
    def test_stale_stream(self):
        self.a.start(0);self.a.last_sample_at=time.monotonic()-3;self.assertFalse(self.a.running);self.assertTrue(self.a.state()['stream_open']);self.assertIn('stalled',self.a.state()['warning']);self.a.start(0);self.assertEqual(self.sd.opens,2)
    def test_shared_recording(self):
        self.a.start(0); sid,q=self.a.subscribe();self.rec.start(0,self.path);self.a.stream.push();self.a.stream.push();r=self.rec.stop();self.assertEqual(self.sd.opens,1);self.assertTrue(self.a.running);self.assertEqual(r['dropped_frames'],0);self.assertEqual(q.qsize(),2)
        with wave.open(str(self.path)) as f:self.assertEqual(f.getnframes(),2048)
    def test_recording_without_live(self):
        self.rec.start(0,self.path);self.a.stream.push();self.rec.stop();self.assertFalse(self.a.running);self.assertEqual(self.sd.closes,1)
        with wave.open(str(self.path)) as f:self.assertEqual(f.getnframes(),1024)
    def test_live_stop_during_recording(self):
        self.a.start(0);self.rec.start(0,self.path);self.a.stop();self.assertTrue(self.a.running);self.a.stream.push();self.rec.stop();self.assertTrue(self.a.running)
    def test_switch_blocked_during_recording(self):
        self.rec.start(0,self.path)
        with self.assertRaises(RuntimeError):self.a.start(1)
        with self.assertRaises(RuntimeError):self.a.reset()
    def test_recording_different_device_rejected(self):
        self.a.start(0)
        with self.assertRaises(RuntimeError):self.rec.start(1,self.path)
    def test_recording_stall_finalizes(self):
        self.rec.start(0,self.path);self.a.stream.push();self.a.last_sample_at=time.monotonic()-3
        self.rec._thread.join(1);self.assertFalse(self.rec._thread.is_alive());r=self.rec.stop();self.assertIn('stalled',r['status'])
        with wave.open(str(self.path)) as f:self.assertEqual(f.getnframes(),1024)
    def test_queue_drops_are_individual(self):
        self.a.start(0);_,q=self.a.subscribe(maxsize=1);_,q2=self.a.subscribe(maxsize=6);self.a.stream.push();self.a.stream.push();self.assertEqual(q.dropped_frames,1024);self.assertEqual(q2.dropped_frames,0)
    def test_queue_delivery_outside_feed_lock(self):
        self.a.start(0);_,q=self.a.subscribe()
        original=q.put_nowait
        def put(payload):
            done=threading.Event()
            t=threading.Thread(target=lambda:(self.a.state(),done.set()),daemon=True)
            t.start();self.assertTrue(done.wait(.5),'queue delivery held feed lock');t.join()
            original(payload)
        q.put_nowait=put;self.a.stream.push();self.assertEqual(q.qsize(),1)
    def test_receive_output_reopen_while_capture_active(self):
        self.a.start(0);out=rx_output.ReceiverOutputs()
        try:
            first=out.configure('MacBook Pro Speakers');self.assertEqual(self.sd.opens,2)
            out.feed(first['token'],np.zeros(2048,dtype=np.float32).tobytes(),muted=True)
            second=out.configure('MacBook Pro Speakers');self.assertEqual(self.sd.opens,3)
            self.assertNotEqual(first['token'],second['token']);self.assertTrue(self.a.running)
            self.assertEqual([d['name'] for d in rx_output.output_devices()],['MacBook Pro Speakers'])
        finally:out.stop()
    def test_native_lifecycle_lock(self):
        self.a.start(0);done=threading.Event()
        with PA_LOCK:
            t=threading.Thread(target=lambda:(self.a.stop(),done.set()),daemon=True);t.start();self.assertFalse(done.wait(.05))
        self.assertTrue(done.wait(1));t.join()
if __name__=='__main__':unittest.main()
