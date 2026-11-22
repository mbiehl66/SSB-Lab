"""Sanity/integration tests for digital-mode suppression sweep."""
from __future__ import annotations
import unittest
import numpy as np
from scipy.signal import butter,sosfilt
from benchmark_digital_noise_suppressors_20261122 import apply_filter,synth,decode,MODES

class DigitalSuppressionSmoke(unittest.TestCase):
 def test_causal_iir_finite_and_chunk_invariant(self):
  r=np.random.default_rng(201).standard_normal(48000).astype("float32")*.05
  sos=butter(4,[900,1100],btype="bandpass",fs=48000,output="sos")
  a=sosfilt(sos,r)
  zi=np.zeros((len(sos),2))
  blocks=[]
  for start in range(0,len(r),2048):
   b,zi=sosfilt(sos,r[start:start+2048],zi=zi)
   blocks.append(b)
  np.testing.assert_allclose(a,np.concatenate(blocks),atol=1e-10)

 def test_all_profiles_keep_audio_shape_and_finite(self):
  rng=np.random.default_rng(901)
  x=rng.standard_normal(48000).astype("float32")*.005
  for mode in ("BPSK31","RTTY"):
   for profile in ("raw","bp_wide","bp_target","bp_tight",
                   "notch_1030","bp_target_notch_1030",
                   "spectral_025","mask_025","multi_025",
                   "spectral_mask_035","multi_spectral_035","all_025"):
    with self.subTest(mode=mode,profile=profile):
     y,typ=apply_filter(x,mode,profile)
     self.assertEqual(x.shape,y.shape)
     self.assertTrue(np.isfinite(y).all())

 def test_all_modes_clean_ground_truth_recovered(self):
  for mode in MODES:
   with self.subTest(mode=mode):
    text="CQ TEST DE W1AW 599 73 K" if mode!="RTTY" else "CQ TEST DE W1AW 599 73"
    x=synth(text,mode,1000)
    got,diag,dt=decode(x,mode)
    self.assertEqual(got,text)

if __name__=="__main__": unittest.main()
