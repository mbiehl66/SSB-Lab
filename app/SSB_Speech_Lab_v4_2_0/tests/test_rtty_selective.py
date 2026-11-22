#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental selective MARK/SPACE demodulator unit + DigitalSession tests.

Synthetic transmission test fixtures use the repo's own known-text RTTY
transmitter. This is not independent real-contest statistical validation.
"""
import sys
import time
import unittest
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydigi_vendor.transmit import rtty_encode
from ssb.digital.digital import (
    DIGITAL_MODES, DigitalSession, RTTY_CF_ORDER, decoder_for)
from ssb.digital.rtty_selective import SelectiveRttyStream
from ssb.digital.rtty_pair_frame import PairFrameRTTY

SR=48000
A='CQ CQ DE VA3AAA TEST 599 599 K'
B='QRZ QRZ DE W6BBB RYRY 599 73 K'


def run_receiver(x, cls=SelectiveRttyStream, tone=1000):
    d=cls(tone_hz=tone)
    got=''
    x=np.pad(np.asarray(x,np.float32),(0,SR))
    for i in range(0,len(x),4096):
        got+=d.process(x[i:i+4096])
    return got, d.diagnostics()


class SelectiveRttyTests(unittest.TestCase):
    def test_mode_and_diagnostics(self):
        self.assertIn('rtty_selective',DIGITAL_MODES)
        self.assertIn('selective',decoder_for('rtty_selective'))
        self.assertEqual(tuple(RTTY_CF_ORDER),('multi','mask','spectral'))

    def test_clean_known_text_no_false_notches(self):
        tx=rtty_encode(A,tone_hz=1000)
        got,stat=run_receiver(tx)
        self.assertEqual(got,A)
        self.assertEqual(stat['mark_hz'],915.0)
        self.assertEqual(stat['space_hz'],1085.0)
        self.assertFalse(stat['afc_enabled'])
        self.assertFalse(stat['retune_from_signal'])
        self.assertFalse(stat['adjacent_notches_enabled'])

    def test_wrong_station_alone_rejected(self):
        tx=rtty_encode(B,tone_hz=1050)
        got,stat=run_receiver(tx)
        self.assertEqual(got,'')
        self.assertEqual(stat['center_hz'],1000.0)

    def test_simultaneous_50hz_neighbor_6db_down(self):
        wanted=rtty_encode(A,tone_hz=1000)
        neighbor=rtty_encode(B,tone_hz=1050)
        n=max(len(wanted),len(neighbor))
        a=np.pad(wanted,(0,n-len(wanted)))
        b=np.pad(neighbor,(0,n-len(neighbor)))
        mix=a+0.5*b
        got,diag=run_receiver(mix)
        self.assertEqual(got,A)
        self.assertTrue(diag['adjacent_notches_enabled'])
        self.assertAlmostEqual(diag['competing_pair_offset_hz'],50,delta=8)
        self.assertEqual((diag['mark_hz'],diag['space_hz']), (915,1085))

    def test_noise_only_does_not_activate_competitor_notches(self):
        audio=(np.random.default_rng(0)
               .standard_normal(SR*3).astype(np.float32)*0.02)
        got,stat=run_receiver(audio)
        self.assertEqual(got,'')
        self.assertFalse(stat['adjacent_notches_enabled'])
        self.assertEqual(stat['center_hz'],1000)

    def test_initial_buffer_latency(self):
        tx=rtty_encode(A,tone_hz=1000)
        d=SelectiveRttyStream(tone_hz=1000)
        self.assertEqual(d.process(tx[:SR]),'')
        self.assertFalse(d.diagnostics()['selective_ready'])
        got=''
        for i in range(SR,len(tx),4096):
            got+=d.process(tx[i:i+4096])
        tail=np.zeros(SR,np.float32)
        for i in range(0,len(tail),4096):
            got+=d.process(tail[i:i+4096])
        self.assertEqual(got,A)

    def test_app_digital_session_integration(self):
        session=DigitalSession()
        text=A
        tx=rtty_encode(text,tone_hz=1000)
        try:
            session.start_stream(mode='rtty_selective',tone_hz=1000)
            for i in range(0,len(tx),4096):
                session.feed(tx[i:i+4096])
            for i in range(0,SR,4096):
                session.feed(np.zeros(min(4096,SR-i),np.float32))
            deadline=time.monotonic()+10
            got=''
            while time.monotonic()<deadline:
                got=''.join(x['text'] for x in session.text_since(0))
                if len(got)>=len(text):
                    break
                time.sleep(.05)
            self.assertEqual(got,text)
            self.assertEqual(session.decoder.diagnostics()['center_hz'],1000)
        finally:
            session.stop()


if __name__=='__main__':
    unittest.main()
