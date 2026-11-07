import unittest
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rn_variants import (Parameters,get_onsets,post_correction,process_three,
  rnnoise_stock_and_vad,_frame_rms_db,FS,HOP)
from paired_baseline import rnnoise_process

class TestRNComponents(unittest.TestCase):
    def test_detector_requires_confident_vad(self):
        rng=np.random.default_rng(12)
        e=rng.standard_normal(4*FS).astype(np.float32)*.003
        e[2*FS:]+=rng.standard_normal(2*FS).astype(np.float32)*.2
        vad=np.full(len(e)//HOP,.08,dtype=np.float32)
        self.assertEqual(get_onsets(e,vad),[])

    def test_detector_transient_and_refractory(self):
        rng=np.random.default_rng(5)
        x=.002*rng.standard_normal(FS*5).astype(np.float32)
        x[2*FS:]+=.15*rng.standard_normal(FS*3).astype(np.float32)
        vad=np.full(len(x)//HOP,.1,dtype=np.float32)
        vad[200:]=.9
        hits=get_onsets(x,vad)
        self.assertTrue(any(abs(t-200)<=2 for t in hits),f'found: {hits}')
        self.assertTrue(all((b-a)>25 for a,b in zip(hits,hits[1:])))

    def test_variants_are_exactly_stock_without_onset(self):
        rng=np.random.default_rng(4)
        x=rng.normal(0,.07,FS).astype(np.float32)
        y=(x*.2).astype(np.float32)
        for m in ('stock','fast-rise','onset-floor'):
            actual,diag=post_correction(x,y,[],m)
            np.testing.assert_array_equal(y,actual)
            self.assertEqual(diag['modified_bins'],0)

    def test_floor_limits_to_onset_and_preserves_late_audio(self):
        t=np.arange(2*FS)/FS
        x=(.13*np.sin(2*np.pi*1050*t)).astype(np.float32)
        stock=.03*x
        y,diag=post_correction(x,stock,[100],'onset-floor')
        self.assertEqual(len(y),len(stock))
        self.assertGreater(diag['modified_bins'],0)
        self.assertGreater(np.sqrt(np.mean(y[8100:8400]**2)),np.sqrt(np.mean(stock[8100:8400]**2)))
        np.testing.assert_allclose(y[12800:15500],stock[12800:15500],atol=1e-7)

    def test_fast_rise_anticipates_known_future_gain_not_all_speech(self):
        t=np.arange(2*FS)/FS
        x=(.14*np.sin(2*np.pi*920*t)).astype(np.float32)
        stock=x*.03
        stock[round(1.02*FS):]=x[round(1.02*FS):]*.8
        y,diag=post_correction(x,stock,[100],'fast-rise')
        self.assertGreater(diag['modified_bins'],0)
        self.assertGreater(np.linalg.norm(y[7900:8160]),np.linalg.norm(stock[7900:8160]))
        np.testing.assert_allclose(y[14000:],stock[14000:],atol=1e-6)

    def test_bad_shapes_and_nan_refused(self):
        x=np.zeros(1000,dtype=np.float32)
        with self.assertRaises(ValueError):post_correction(x,x[:900],[1],'onset-floor')
        x[2]=np.nan
        with self.assertRaises(ValueError):post_correction(x,np.zeros_like(x),[1],'onset-floor')

    def test_authentic_native_stock_is_reproducible_and_aligned(self):
        from native_core import native_stock
        from scipy.signal import correlate, correlation_lags
        n=FS*4
        rng=np.random.default_rng(22)
        x=(rng.standard_normal(n)*.02).astype(np.float32)
        y,v=native_stock(x)
        y2,v2=native_stock(x)
        np.testing.assert_array_equal(y,y2)
        np.testing.assert_array_equal(v,v2)
        self.assertEqual(len(y),len(x))
        self.assertEqual(len(v),len(x)//HOP)
        self.assertTrue(np.all(np.isfinite(y)))
        self.assertTrue(np.all((v>=0)&(v<=1)))


    def test_three_way_mock_interface(self):
        # A mock has no acoustic validity; assure no silent fallback for real run.
        x=np.zeros(20000,dtype=np.float32)
        with patch('rn_variants.rnnoise_stock_and_vad',return_value=(x.copy(),np.zeros(len(x)//80))):
            outputs,meta=process_three(x)
        self.assertEqual(set(outputs),{'rn-stock','rn-fast-rise','rn-onset-floor'})
        self.assertEqual(len(meta['onsets_frames']),0)
        for y in outputs.values():np.testing.assert_array_equal(y,x)

    def test_archived_reference_sizes(self):
        from run_threeway import load_old
        p=Path('/mnt/data/ssb_benchmark/results/per_clip_wer.csv')
        old=load_old(p)
        self.assertEqual(len(old),54)
        self.assertEqual(sum(int(r['n_ref']) for r in old if r['noise']=='solar' and str(r['snr_db'])=='-5' and r['engine']=='dpdfnet2'),536)

if __name__=='__main__':unittest.main()