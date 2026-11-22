#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Built-in contest RTTY integration smoke: API session, fixed tone pair, clean TX."""
import sys
import time
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))

from pydigi_vendor.transmit import rtty_encode
from ssb.digital.digital import (
    DigitalSession, decoder_for, DIGITAL_MODES, FLDIGI_MODES, FLDIGI_MODE_NAMES)
from ssb.digital.rtty_contest import ContestRttyStream, RTTY_CF1, rtty_band_edges


class ContestRttyIntegrationTest(unittest.TestCase):
    def test_mode_routing_and_defaults(self):
        self.assertIn('rtty', DIGITAL_MODES)
        self.assertIn('rtty_fldigi', DIGITAL_MODES)
        self.assertNotIn('rtty', FLDIGI_MODES)
        self.assertIn('rtty_fldigi', FLDIGI_MODES)
        self.assertEqual(FLDIGI_MODE_NAMES['rtty_fldigi'],'RTTY')
        self.assertIn('built-in', decoder_for('rtty'))
        self.assertEqual(RTTY_CF1,{'multi':.02,'mask':.18,'spectral':.28})
        self.assertEqual(rtty_band_edges(1000),(820,1180))

    def test_digital_session_continuous_clean_rtty(self):
        sess=DigitalSession()
        message='CQ CQ DE VA3AAA TEST 599 599 K'
        samples=rtty_encode(message,tone_hz=1000)
        try:
            sess.start_stream(mode='rtty',tone_hz=1000)
            for i in range(0,len(samples),4096):
                sess.feed(samples[i:i+4096])
            deadline=time.monotonic()+8
            decoded=''
            while time.monotonic()<deadline:
                decoded=''.join(x['text'] for x in sess.text_since(0))
                if len(decoded)>=len(message):break
                time.sleep(.05)
            self.assertEqual(decoded,message)
            diag=sess.decoder.diagnostics()
            self.assertEqual(diag['mark_hz'],915)
            self.assertEqual(diag['space_hz'],1085)
            self.assertEqual(diag['center_hz'],1000)
            self.assertFalse(diag['afc_enabled'])
            self.assertFalse(diag['retune_from_signal'])
        finally:
            sess.stop()

if __name__=='__main__':
    unittest.main()
