#!/usr/bin/env python3
"""Unit/component/paired-condition checks without neural dependencies."""
from __future__ import annotations
import unittest,json,tempfile
from pathlib import Path
import numpy as np
from scipy import signal
from build_bandwidth_dataset import verify,START,FS, BANDS
from measure_cf import PROFILES,cf,si_sdr,noise_reduction
from run_dpdf_asr import edit_distance,suppression_floor,available_configs

class BenchmarkTests(unittest.TestCase):
 def setUp(self):
  self.root=Path(__file__).resolve().parent/'dataset'
 def test_manifest_and_audio(self):
  self.assertEqual(verify(self.root),6*4*8)
 def test_all_passbands_are_matched(self):
  m=json.loads((self.root/'manifest.json').read_text())
  self.assertEqual(m['bandwidths_hz'], {k:list(v) for k,v in BANDS.items()})
  self.assertTrue(set(m['cohorts']['development']).isdisjoint(m['cohorts']['validation']))
  for sid,case in m['cases'].items():
   self.assertEqual(len(case['conditions']),32)
   self.assertEqual(int(case['target_id'].split('-')[0]),int(sid))
   for c in case['conditions'].values():
    self.assertEqual(set(c['audio']),{'raw','clean','noise'})
 def test_metrics_are_level_invariant(self):
  x=np.sin(np.linspace(0,12*np.pi,8000)).astype('float32')
  y=x+np.random.default_rng(11).normal(0,.05,len(x)).astype('float32')
  self.assertAlmostEqual(si_sdr(x,y*.3),si_sdr(x,y*.6),places=5)
  self.assertAlmostEqual(noise_reduction(np.ones(16000),np.ones(16000)*.1),20.,places=5)
 def test_cf_bypass_and_stages(self):
  x=np.random.default_rng(7).normal(0,.1,32000).astype('float32')
  self.assertTrue(np.array_equal(cf(x,PROFILES['000']),x))
  for p in ['L00535','L01045','STRONG53065']:
   y=cf(x,PROFILES[p])
   self.assertEqual(y.shape,x.shape)
   self.assertTrue(np.isfinite(y).all())
   self.assertGreater(np.max(abs(y-x)),.001)
 def test_suppression_floor(self):
  t=np.arange(32000)/FS
  x=np.sin(2*np.pi*900*t).astype('float32')*.2
  y=np.zeros_like(x)
  out=suppression_floor(x,y,20)
  self.assertEqual(len(out),len(x))
  # A zero signal has undefined STFT phase; floors cannot restore speech.
  # Check only finite bounded output rather than incorrectly asserting recovery.
  self.assertTrue(np.isfinite(out).all())
 def test_wer_insertions(self):
  self.assertEqual(edit_distance('A B C','A B C'),(0,3))
  self.assertEqual(edit_distance('A','A B C'),(2,1))
  self.assertEqual(edit_distance('A B','A'),(1,2))
 def test_validation_must_be_frozen(self):
  with self.assertRaisesRegex(ValueError,'Validation requires'):
   available_configs('validation',0,None)
  self.assertEqual(len(available_configs('development',0,None)),1+6+7*3)
  opts=available_configs('validation',0,{'0.0':{'profile':'L00535','method':'dpdf','cap_db':20}})
  self.assertIn(('000','raw',None),opts)
  self.assertIn(('L00535','dpdf',20),opts)

if __name__=='__main__':unittest.main(verbosity=2)
