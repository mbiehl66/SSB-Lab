"""Server filter regression tests; actual Node worklets, no model stubs here."""
import unittest
from pathlib import Path
import numpy as np
import soundfile as sf

from ssb.radio_server.controlled_pipeline import ControlledPipeline, LADDER
from ssb.radio_server.legacy import LegacyDSP
from ssb.radio_server.dsp import Receiver

FS=48000
def render(engine,x,block=256):
    return np.concatenate([engine.process(x[i:i+block]) for i in range(0,len(x),block)])
def tone(y,f):
    n=len(y)
    return 2*abs(np.dot(y,np.exp(-2j*np.pi*f*np.arange(n)/FS)))/n

class FilterParity(unittest.TestCase):
    def test_shared_front_4_and_8_pole(self):
        t=np.arange(FS*2)/FS
        x=(.03*np.sin(2*np.pi*700*t)+.03*np.sin(2*np.pi*3200*t)+.06*np.sin(2*np.pi*1500*t)).astype('<f4')
        result=[]
        for order in (4,8):
            cfg=dict(params=dict(enable_blanker=False,enable_bandpass=True,band_low=300,band_high=1800,
                                 band_order=order,enable_notch=True,notch=1,enable_nr=False,fast_path=True),
                     notches=[dict(freq=1500,width=100,depth=1,kind='manual')],output=None)
            front=LegacyDSP('front',True,cfg)
            actual=LegacyDSP('conventional',True,dict(cfg,separate_front=True))
            try:
                expected=render(front,x);y=render(actual,x)
                np.testing.assert_array_equal(y,expected)
                result.append(tone(y[-FS:],3200))
                self.assertLess(tone(y[-FS:],1500),.001)
                self.assertGreater(tone(y[-FS:],700),.02)
            finally:front.close();actual.close()
        self.assertLess(result[1],result[0]/5)
        print('3200 Hz residual (4/8 pole):',result)

    def test_controls_and_mode_policy(self):
        p=ControlledPipeline(Receiver('af'),'normal',config=dict(params=dict(enable_notch=False,enable_blanker=False)))
        try:
            p.command(dict(type='settings',params=dict(gain=1.2)))
            old=p.legacy;g=p.generation
            p.command(dict(type='settings',params=dict(gain=1.4,nr=.7,chain_strength=dict(mask=.7,spectral=.7,multi=0))))
            self.assertIs(p.legacy,old);self.assertEqual(p.generation,g)
            self.assertEqual(p.legacy.config['output']['gain'],1.4)
            p.command(dict(type='toggle',id='furnace_comb'))
            self.assertEqual(p.legacy.config['furnace_floor'],800)
            p.command(dict(type='settings',params=dict(furnace_filter_low=True,solar_margin=4)))
            self.assertEqual(p.legacy.config['furnace_floor'],120)
            self.assertEqual(p.legacy.config['solar_margin'],4)
            self.assertEqual(p.legacy.config['solar_profile'],'fast60')
            p.command(dict(type='app_mode',value='digital'))
            self.assertFalse(p.legacy.config['furnace'])
            self.assertTrue(p.legacy.config['params']['fast_path'])
            self.assertFalse(p.legacy.config['params']['enable_nr'])
            p.command(dict(type='toggle',id='furnace_comb'))
            self.assertTrue(p.legacy.config['furnace'])
            self.assertEqual(p.legacy.config['furnace_floor'],200)
            p.command(dict(type='app_mode',value='ssb'))
            self.assertTrue(p.legacy.config['furnace'])
            self.assertEqual(p.legacy.config['furnace_floor'],120)
            p.command(dict(type='toggle',id='enable_notch'))
            self.assertFalse(p.legacy.config['furnace'])
            p.command(dict(type='listening',value='contest'))
            self.assertEqual(p.legacy.config['params']['blanker_mode'],'classic')
            self.assertEqual(p.legacy.delay_ms,1024/48)
        finally:p.close()

    def test_archived_if_waveform_partition(self):
        root=Path(__file__).resolve().parents[3]
        path=root/'experiments/radio-server-skip-recovery-20261124/raw/mac-full-server/input-if.wav'
        self.assertTrue(path.is_file(),path)
        x,sr=sf.read(path,dtype='float32');self.assertEqual(sr,FS)
        self.assertEqual(x.ndim,1)
        cfg=dict(params=dict(enable_blanker=False,enable_bandpass=True,band_low=250,band_high=2950,
                             enable_notch=False,enable_nr=True,chain_order=['mask','spectral','multi'],
                             chain_enabled=dict(mask=True,spectral=True,multi=True),
                             chain_strength=dict(mask=.25,spectral=.5,multi=.1),gain=1),
                 output=dict(match=False,lufsTarget=False,finalBandLimit=False),separate_front=True)
        d=LegacyDSP('conventional',False,cfg)
        try:
            af=Receiver('if',12000,'lsb').process(x)
            a=render(d,af,256)
            d.reset();b=render(d,af,512)
            np.testing.assert_allclose(a,b,atol=2e-7,rtol=1e-6)
            self.assertTrue(np.isfinite(a).all())
            self.assertGreater(np.sqrt(np.mean(a*a)),1e-4)
            print('Archived IF replay:',len(x),'samples; max partition difference',float(np.max(abs(a-b))))
        finally:d.close()

if __name__=='__main__':unittest.main()
