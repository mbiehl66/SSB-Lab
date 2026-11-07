"""Opt-in real offline-ASR integration test (no RNNoise substitution)."""
import csv,io,unittest
from zipfile import ZipFile
from pathlib import Path
import numpy as np
from paired_baseline import (ARCHIVE,SAMPLE_IDS,load_source,prepare_input,solar_noise,transcribe,edits)
from run_threeway import load_old

class TestASRIntegration(unittest.TestCase):
 def test_exact_archived_raw_reference(self):
  try:from faster_whisper import WhisperModel
  except ImportError:self.skipTest('ASR offline wheelhouse not installed')
  mpath=Path('/mnt/data/whisper_local')
  if not mpath.is_dir():self.skipTest('Local Whisper checkpoint missing')
  ref=load_old(Path('/mnt/data/ssb_benchmark/results/per_clip_wer.csv'))
  model=WhisperModel(str(mpath),device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
  with ZipFile(ARCHIVE) as z:
   mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
   cid=SAMPLE_IDS[0]
   row,x=load_source(z,mani,cid)
   seed=20261106+int(cid.split('_')[1])*53-5*109
   mixed=prepare_input(x,'gaussian',-5,np.random.default_rng(seed),None)
   hyp=transcribe(model,mixed,float(row['eval_start_s']))
   old=next(r for r in ref if r['clip_id']==cid and r['noise']=='gaussian' and r['snr_db']=='-5' and r['engine']=='unprocessed')
   self.assertEqual(hyp,old['hypothesis'],'ASR or synthesis no longer reproduces archived comparison')
   e=edits(row['eval_reference_text'],hyp)
   self.assertEqual((e['S'],e['D'],e['I']),tuple(int(old[k]) for k in ('S','D','I')))

if __name__=='__main__':unittest.main()

# Additional direct native and provenance checks (no model fitting).
class TestNativeValidation(unittest.TestCase):
 def test_native_delay_correction_multiple_speakers(self):
  from native_core import native_stock
  from scipy.signal import correlate, correlation_lags
  with ZipFile(ARCHIVE) as z:
   mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
   for cid in SAMPLE_IDS:
    _,x=load_source(z,mani,cid)
    x=x[:80000]
    y,vad=native_stock(x)
    c=correlate(y,x,mode='full',method='fft')
    lags=correlation_lags(len(y),len(x),mode='full')
    lag=int(lags[int(np.argmax(abs(c)))])
    self.assertLessEqual(abs(lag),8,(cid,lag))

 def test_archived_raw_with_recorded_solar_noise(self):
  from faster_whisper import WhisperModel
  from paired_baseline import SAMPLE_IDS,solar_noise
  m=WhisperModel('/mnt/data/whisper_local',device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
  prior=load_old(Path('/mnt/data/ssb_benchmark/results/per_clip_wer.csv'))
  with ZipFile(ARCHIVE) as z:
   mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
   cid=SAMPLE_IDS[1];row,x=load_source(z,mani,cid)
   snr=0
   rng=np.random.default_rng(20261106+int(cid.split('_')[1])*53+int(snr)*109+123)
   mixed=prepare_input(x,'solar',snr,rng,solar_noise())
   hyp=transcribe(m,mixed,float(row['eval_start_s']))
   old=next(r for r in prior if r['clip_id']==cid and r['noise']=='solar' and r['snr_db']=='0' and r['engine']=='unprocessed')
   self.assertEqual(hyp,old['hypothesis'])