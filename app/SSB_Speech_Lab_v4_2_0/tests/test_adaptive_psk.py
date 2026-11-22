"""Fast safety and state tests for experimental four-mode adaptive PSK."""
from __future__ import annotations
import re,unittest
import numpy as np
from pydigi_vendor.transmit import psk_encode
from experimental_adaptive_psk import AdaptivePSK,analyze_audio,configure_kaiser055
from pydigi_vendor.streaming import StreamingPSK
WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
MSG="CQ DE VE3ABC 599 73"

def render(audio,mod,speed,step):
 rx=AdaptivePSK(tone_hz=1000,modulation=mod,speed=speed)
 got="".join(rx.process(audio[i:i+step]) for i in range(0,len(audio),step))+rx.finish()
 return WARN.sub("",got),rx.diagnostics()

class AdaptiveSafety(unittest.TestCase):
 def test_policy_has_no_text_or_ground_truth_or_oracle_input(self):
  obj=AdaptivePSK(speed=31,modulation="bpsk")
  features={"valid":True,"carrier_snr_proxy_db":4.0,
            "qsb_envelope_spread_db":5.0,"nearby_interferer_evidence":False}
  self.assertEqual(obj._select(features)[0],"selective")
  obj._last_selected="selective"
  features["carrier_snr_proxy_db"]=11.0
  self.assertEqual(obj._select(features)[0],"selective")
  features["carrier_snr_proxy_db"]=15.0
  self.assertEqual(obj._select(features)[0],"nominal")
  features["qsb_envelope_spread_db"]=22.0
  features["carrier_snr_proxy_db"]=1.0
  self.assertEqual(obj._select(features)[0],"nominal")
  features["qsb_envelope_spread_db"]=4.0
  features["carrier_snr_proxy_db"]=22.0
  features["nearby_interferer_evidence"]=True
  self.assertEqual(obj._select(features)[0],"selective")

 def test_qpsk_policy_gates_blind_acquisition(self):
  o=AdaptivePSK(modulation="qpsk",speed=63)
  f={"valid":True,"carrier_snr_proxy_db":25.0,
     "qsb_envelope_spread_db":2.0,"nearby_interferer_evidence":False}
  self.assertEqual(o._select(f)[0],"blind")
  f["qsb_envelope_spread_db"]=15
  self.assertEqual(o._select(f)[0],"nominal")
  f["qsb_envelope_spread_db"]=2
  f["nearby_interferer_evidence"]=True
  self.assertEqual(o._select(f)[0],"nominal")
  f["nearby_interferer_evidence"]=False
  f["carrier_snr_proxy_db"]=2
  self.assertEqual(o._select(f)[0],"nominal")

 def test_four_modes_clean_nonstreaming_chunk_invariance(self):
  for mod in ("bpsk","qpsk"):
   for speed in (31,63):
    with self.subTest(mod=mod,speed=speed):
     audio=psk_encode(MSG,modulation=mod,speed=speed)
     text1,d1=render(audio,mod,speed,len(audio))
     text2,d2=render(audio,mod,speed,1237)
     self.assertEqual(text1,text2)
     self.assertEqual(text1,MSG)
     self.assertEqual(d1["adaptive_selected"],d2["adaptive_selected"])
     self.assertFalse(d1["afc_reenabled"])
     self.assertTrue(d1["adaptive_receiver_locked_for_burst"])

 def test_probing_under_minimum_does_not_erase_text(self):
  audio=psk_encode(MSG,modulation="bpsk",speed=31)
  r=AdaptivePSK(speed=31,modulation="bpsk")
  self.assertEqual(r.process(audio[:1000]),"")
  output=r.process(audio[1000:])+r.finish()
  self.assertEqual(WARN.sub("",output),MSG)

 def test_sample_feature_labels_uncalibrated(self):
  x=psk_encode(MSG,modulation="bpsk",speed=31)
  f=analyze_audio(x[:int(3.5*48000)],tone_hz=1000,speed=31)
  self.assertTrue(f["valid"])
  self.assertFalse(f["calibrated_snr"])
  self.assertTrue(np.isfinite(f["carrier_snr_proxy_db"]))

 def test_burst_reset_hysteresis_only_after_explicit_gap(self):
  o=AdaptivePSK(modulation="bpsk",speed=31)
  a=psk_encode(MSG,modulation="bpsk",speed=31)
  s=o.process(a)+o.finish()
  self.assertEqual(WARN.sub("",s),MSG)
  self.assertIsNotNone(o.selected)
  previous=o.selected
  o.begin_new_burst()
  self.assertIsNone(o.selected)
  self.assertEqual(o._last_selected,previous)
  s=o.process(a)+o.finish()
  self.assertEqual(WARN.sub("",s),MSG)
  self.assertEqual(o.diagnostics()["adaptive_burst_number"],2)

if __name__=="__main__":unittest.main()
