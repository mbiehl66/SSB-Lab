"""Boundary/lifecycle tests with real scheduler and isolated IPC/model fixtures."""
import time
import unittest
from threading import Event
from unittest.mock import patch
import numpy as np
from ssb.radio_server.scheduled_neural import ScheduledNeural, encode, decode


class EchoBackend:
    native_sr=16000
    packet_size=480
    def __init__(self, config): self.closed=False
    def process(self, x): return x.copy()
    def reset(self): pass
    def close(self): self.closed=True


class IPCFixture:
    def __init__(self, script, *args):
        self.calls=[]; self.closed=False; self.tracker=None
        self.cursor=0; self.pending=np.empty(0,dtype='<f4')
    def request(self, m):
        self.calls.append(m)
        if m['op'] in ('init','reset'):
            self.cursor=0;self.pending=np.empty(0,dtype='<f4');self.tracker=None
            return {'ok':True}
        if 'tracker_update' in m:self.tracker=m['tracker_update']
        x=decode(m['pcm']);chunks=[]
        if m['signal_mode']=='ssb':
            self.pending=np.concatenate((self.pending,x))
            while len(self.pending)>=480:
                chunks.append(dict(start=self.cursor,pcm=encode(self.pending[:480])))
                self.pending=self.pending[480:];self.cursor+=480
        return dict(ok=True,pcm=m['pcm'],chunks=chunks,monitor=None,output_meter=None,
                    scheduler_monitor=None,active_notches=len(self.tracker['notches']) if self.tracker else 0,
                    tracker=self.tracker,vad_frames=[])
    def close(self):self.closed=True


class AnalysisFixture:
    def __init__(self,config):
        self.config=config;self.inputs=[];self.version=0;self.latest=None;self.resets=0;self.closed=False
    def snapshot(self):return self.version,self.latest
    def submit(self,x):
        self.inputs.append(x.copy());self.version+=1
        self.latest={'notches':[{'freq':1500,'width':8,'depth':20}],'lines':1}
    def reset(self):self.latest=None;self.version+=1;self.resets+=1
    def close(self):self.closed=True


class ScheduledTrackingTest(unittest.TestCase):
    def setUp(self):
        for target,fixture in [('ssb.radio_server.legacy.NodeIPC',IPCFixture),
                               ('ssb.radio_server.legacy.AsyncTracking',AnalysisFixture),
                               ('ssb.radio_server.dpdf.DpdfPackets',EchoBackend)]:
            p=patch(target,fixture);p.start();self.addCleanup(p.stop)
    def make(self,**kwargs):
        cfg=dict(dpdf_packet_ms=10,dpdf_lag_samples=2654,dpdf_buffer_ms=30,
                 recover_inference=True,dpdf_gap_policy='stride3',reference_buffer_ms=30)
        cfg.update(kwargs);d=ScheduledNeural('dpdfnet',True,cfg);self.addCleanup(d.close);return d
    def audio(self,d):return [m for m in d.ipc.calls if m['op']=='audio']
    def test_one_submission_and_causal_update_across_splits(self):
        d=self.make(furnace=True,solar=True);x=np.arange(512,dtype='<f4')/4096
        np.testing.assert_array_equal(d.process(x),x)
        first=self.audio(d);self.assertEqual(len(first),2)
        self.assertIsNone(first[0]['tracker_update']);self.assertNotIn('tracker_update',first[1]);self.assertEqual(d.active_notches,0)
        self.assertEqual(len(d.analysis.inputs),1);np.testing.assert_array_equal(d.analysis.inputs[0],x)
        np.testing.assert_array_equal(d.process(x),x);second=self.audio(d)[len(first):]
        self.assertEqual(sum('tracker_update' in m for m in second),1)
        self.assertEqual(second[0]['tracker_update']['lines'],1);self.assertEqual(d.active_notches,1)
        self.assertEqual(len(d.analysis.inputs),2);self.assertTrue(d.config['async_tracking']);self.assertEqual(d.extra,0)
        self.assertEqual(d.tracker_status['lines'],1)
    def test_digital_suspends_analysis_and_reset_clears_notches(self):
        d=self.make(auto_notch=True);x=np.ones(256,dtype='<f4')*.05
        d.process(x);d.process(x);self.assertEqual(d.active_notches,1)
        n=len(d.analysis.inputs);d.set_signal_mode('digital');d.process(x)
        self.assertEqual(len(d.analysis.inputs),n);self.assertIsNone(d.tracker_status)
        self.assertEqual(d.active_notches,0);self.assertEqual(d.analysis.resets,1)
        self.assertNotIn('tracker_update',self.audio(d)[-1]);submitted=d.schedule_state()['neural']['submitted']
        d.process(x);self.assertEqual(d.schedule_state()['neural']['submitted'],submitted)
        d.set_signal_mode('ssb');d.process(x);self.assertEqual(d.analysis.resets,2)
        self.assertIsNone(self.audio(d)[-1]['tracker_update']);self.assertEqual(d.active_notches,0)
        d.process(x);self.assertEqual(d.active_notches,1)
        d.reset();self.assertEqual(d.active_notches,0);self.assertIsNone(d.tracker_status)
    def test_expired_result_clears_active_notches(self):
        d=self.make(furnace=True);x=np.zeros(256,dtype='<f4')
        d.process(x);d.process(x);self.assertEqual(d.active_notches,1)
        d.analysis.latest=None;d.analysis.version+=1;d.process(x)
        self.assertEqual(d.active_notches,0);self.assertIsNone(d.tracker_status)
    def test_invalid_combinations(self):
        for cfg in (dict(furnace=True,async_tracking=False),dict(solar=True,reference_buffer_ms=50),
                    dict(solar=True,auto_notch=True),dict(furnace=True,params={'enable_notch':False}),
                    dict(solar=True,notches=[{'freq':1500}])):
            with self.subTest(cfg=cfg),self.assertRaises(ValueError):self.make(**cfg)
    def test_tracker_off_keeps_reference_compensation(self):
        d=self.make(reference_buffer_ms=50);self.assertIsNone(d.analysis);self.assertEqual(d.extra,960)
        d.process(np.zeros(256,dtype='<f4'));self.assertNotIn('tracker_update',self.audio(d)[0])
    def test_close_owns_tracker_and_backend(self):
        d=self.make(furnace=True);d.close();self.assertTrue(d.analysis.closed);self.assertTrue(d.dpdf.closed);self.assertTrue(d.ipc.closed)


if __name__=='__main__':unittest.main()
