import unittest
import numpy as np
from ssb.radio_server.sideband import SidebandControl
from ssb.radio_server.dsp import Receiver

class SidebandTest(unittest.TestCase):
    def test_fresh_mode_manual_override_and_staleness(self):
        now=[0.];r=Receiver('if');c=SidebandControl('usb',True,lambda:now[0])
        self.assertFalse(c.apply(r));self.assertFalse(c.state()['synchronized'])
        c.observe({'mode':'lsb','cached':True});self.assertFalse(c.apply(r))
        c.observe({'mode':'lsb'});self.assertTrue(c.apply(r));self.assertEqual(r.side,'lsb')
        self.assertTrue(c.state()['synchronized']);self.assertFalse(c.apply(r))
        c.observe({'mode':'am'});self.assertFalse(c.apply(r));self.assertFalse(c.state()['synchronized'])
        c.observe({'mode':'usb'});now[0]=4.;self.assertFalse(c.apply(r))
        c.configure('usb');self.assertTrue(c.apply(r));self.assertEqual(r.side,'usb')
        c.observe({'mode':'lsb'});self.assertFalse(c.apply(r))
        c.configure('auto');self.assertTrue(c.apply(r));self.assertEqual(r.side,'lsb')

    def test_if_selects_correct_side_and_reset_matches_fresh(self):
        t=np.arange(48000)/48000;x=np.sin(2*np.pi*11000*t).astype('float32')
        r=Receiver('if',side='usb');a=r.process(x);r.select_sideband('lsb');r.reset();b=r.process(x)
        np.testing.assert_array_equal(b,Receiver('if',side='lsb').process(x))
        ratio=np.sqrt(np.mean(b[4800:]**2)/np.mean(a[4800:]**2))
        self.assertGreater(ratio,100)
