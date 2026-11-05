"""Unit tests for reproducible radio/DPDF evaluation helpers."""
import unittest
import numpy as np
from run_regular_radio import (edit_errors,find_delay,align,spectral_floor,
                               conventional,PROFILE,FS,bandpass)

class RegularRadioTests(unittest.TestCase):
    def test_wer(self):
        self.assertEqual(edit_errors('HELLO WORLD','hello world'),(0,2,2))
        self.assertEqual(edit_errors('HELLO WORLD','hello other world'),(1,2,3))
        self.assertEqual(edit_errors('HELLO WORLD','hello'),(1,2,1))
    def test_000_identity(self):
        x=np.random.default_rng(1).standard_normal(4000).astype('float32')
        np.testing.assert_array_equal(conventional(x,'000'),x)
    def test_delay_alignment(self):
        x=np.random.default_rng(2).normal(size=FS*10).astype('float32')
        delayed=np.r_[np.zeros(640,np.float32),x[:-640]]
        self.assertEqual(find_delay(x,delayed),640)
        self.assertLess(np.mean((align(delayed,640)[:-640]-x[:-640])**2),1.e-12)
    def test_spectral_floor_identity(self):
        x=np.random.default_rng(3).normal(size=FS).astype('float32')
        y=spectral_floor(x,x,20)
        np.testing.assert_allclose(x,y,rtol=.002,atol=.001)
    def test_order_and_strength_valid(self):
        self.assertEqual(PROFILE['W05T15S25'],(5,15,25))
        y=conventional(np.random.default_rng(5).standard_normal(20000).astype('float32')*.01,'W05T15S25')
        self.assertTrue(np.isfinite(y).all())
        self.assertEqual(len(y),20000)

if __name__=='__main__':unittest.main()