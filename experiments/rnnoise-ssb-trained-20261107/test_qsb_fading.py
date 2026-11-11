"""Isolated, compiler-backed validation of actual C RNNoise QSB augmentation."""
import ctypes
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent

class Stats(ctypes.Structure):
    _fields_=[('events',ctypes.c_int),('deepest_db',ctypes.c_float)]

class TestQSB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        src=Path(cls.tmp.name)/'test_qsb.c'
        src.write_text('#include "qsb_fading.h"\n'
                       'int apply(float *x,long n,int fs,unsigned seed,float prob,SSBQSBStats *s) '
                       '{return ssb_qsb_apply(x,n,fs,seed,prob,s);}\n')
        dst=Path(cls.tmp.name)/'libtest_qsb.so'
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-pedantic','-fPIC',
                        '-shared','-I',str(HERE),str(src),'-lm','-o',str(dst)],check=True)
        cls.lib=ctypes.CDLL(str(dst))
        cls.lib.apply.argtypes=[ctypes.POINTER(ctypes.c_float),ctypes.c_long,
                                 ctypes.c_int,ctypes.c_uint,ctypes.c_float,ctypes.POINTER(Stats)]
        cls.lib.apply.restype=ctypes.c_int

    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def process(self,x,seed=42,prob=1.0,fs=8000):
        x=np.ascontiguousarray(x,dtype=np.float32).copy()
        stats=Stats()
        events=self.lib.apply(x.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                              len(x),fs,seed,prob,ctypes.byref(stats))
        return x,events,stats

    def test_off_is_bit_identical(self):
        x=np.linspace(-.8,.8,8000*20,dtype=np.float32)
        out,events,stats=self.process(x,prob=0)
        np.testing.assert_array_equal(out,x)
        self.assertEqual(events,0)
        self.assertEqual(stats.events,0)

    def test_deterministic_with_seed(self):
        x=np.ones(8000*20,dtype=np.float32)
        a,_,_=self.process(x,seed=5)
        b,_,_=self.process(x,seed=5)
        c,_,_=self.process(x,seed=6)
        np.testing.assert_array_equal(a,b)
        self.assertGreater(np.count_nonzero(a!=c),100)

    def test_dips_are_finite_and_continuous(self):
        x=np.ones(8000*20,dtype=np.float32)
        y,events,stats=self.process(x,seed=123)
        self.assertGreaterEqual(events,1)
        self.assertTrue(np.isfinite(y).all())
        self.assertLessEqual(y.max(),1.0000001)
        self.assertLess(y.min(),.70)
        self.assertGreater(y.min(),.09)
        self.assertLess(np.max(np.abs(np.diff(y))),.001)
        self.assertGreaterEqual(stats.deepest_db,3.)

    def test_noise_remains_unchanged_and_instantaneous_snr_falls(self):
        fs=8000
        t=np.arange(fs*20)/fs
        clean=(.1*np.sin(2*np.pi*700*t)).astype(np.float32)
        noise=np.random.default_rng(11).normal(0,.05,len(clean)).astype(np.float32)
        keep=noise.copy()
        faded,events,_=self.process(clean,seed=99,fs=fs)
        np.testing.assert_array_equal(noise,keep)
        self.assertGreater(events,0)
        self.assertLess(np.sqrt(np.mean(faded*faded)),np.sqrt(np.mean(clean*clean)))
        self.assertLess(np.min(np.abs(faded[clean!=0]/clean[clean!=0])),.6)

    def test_probability_matches_fraction_of_sequences(self):
        x=np.zeros(400,dtype=np.float32)
        count=0
        for seed in range(1,501):
            _,k,_=self.process(x,seed=seed,prob=.35,fs=100)
            count+=int(k>0)
        self.assertGreater(count,120)
        self.assertLess(count,230)

if __name__=='__main__':unittest.main()
