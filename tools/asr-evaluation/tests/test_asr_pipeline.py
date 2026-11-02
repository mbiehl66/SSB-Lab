import csv
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from asr_pipeline import edit_distance, words, score, relative_accuracy, evaluate_manifest, summary_by_snr
class TestMetrics(unittest.TestCase):
 def test_accuracy_and_wer(self):
  q=score('the signal is weak', 'the signal weak')
  self.assertEqual(q['wer_pct'],25)
  self.assertEqual(q['word_accuracy_pct'],75)
 def test_over_100(self):
  self.assertEqual(relative_accuracy(75,60),125)
 def test_zero_baseline(self):
  self.assertIsNone(relative_accuracy(75,0))
 def test_zero_reference(self):
  self.assertIsNone(score('', 'hello')['wer_pct'])
 def test_blank_prediction(self):
  self.assertEqual(score('hello there','')['wer_pct'],100)
 def test_insertion_can_exceed_100_wer(self):
  self.assertEqual(score('one', 'one two three')['wer_pct'],200)
 def test_clean_asr_vs_human(self):
  with tempfile.TemporaryDirectory() as d:
   d=Path(d)
   for f in ['clean.wav','front.wav','stock.wav','pilot.wav']:(d/f).write_bytes(b'irrelevant-test-blob')
   m=d/'manifest.csv'
   with m.open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=['clip_id','speaker_id','snr_db','clean_wav','frontend_wav','stock_wav','pilot_wav','reference_text'])
    w.writeheader();w.writerow({'clip_id':'x','speaker_id':'joe','snr_db':'-5', 'clean_wav':'clean.wav','frontend_wav':'front.wav','stock_wav':'stock.wav','pilot_wav':'pilot.wav'})
   transcripts={'clean.wav':'one two three four','front.wav':'one two three', 'stock.wav':'one two', 'pilot.wav':'one two three four'}
   r,t=evaluate_manifest(m,lambda x:transcripts[x.name]);self.assertEqual(len(t),1)
   self.assertEqual(t[0]['frontend_word_accuracy_pct'],75)
   self.assertEqual(t[0]['pilot_asr_vs_frontend_pct'],100/75*100)
   self.assertEqual(r[0]['reference_kind'],'clean_asr')
   self.assertEqual(summary_by_snr(t)[0]['pilot_asr_vs_frontend_pct_mean'],100/75*100)
if __name__=='__main__':unittest.main()
