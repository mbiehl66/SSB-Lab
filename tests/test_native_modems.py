"""Integrated native digital modem and keyed-TX safety tests.

Synthetic same-project waveform tests do not establish on-air performance.
"""
from __future__ import annotations

import re
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

APP = Path(__file__).resolve().parents[1] / 'app' / 'SSB_Speech_Lab_v4_2_0'
sys.path.insert(0, str(APP))

from pydigi_vendor.transmit import psk_encode, rtty_encode
from ssb.digital.native_rx import NATIVE_RX_MODES, build_receiver
from ssb.digital.session import DigitalSession
from ssb.digital.transmit import Transmitter
from ssb.digital.tx_output import preferred_tx_output

WARNING = re.compile(r'\n\[[BQ]PSK(?:31|63) caution:[^]]+\]\n')


def decode(signal, receiver, step=6119):
    return WARNING.sub('', ''.join(
        receiver.process(signal[p:p+step])
        for p in range(0, len(signal), step)))


class NativeDigitalIntegration(unittest.TestCase):
    def test_transmitter_to_receiver_four_psk_and_rtty(self):
        message = 'CQ DE VA3MQS 599 73'
        for mode in ('psk31','psk63','qpsk31','qpsk63','rtty'):
            with self.subTest(mode=mode):
                if mode == 'rtty':
                    waveform = rtty_encode(message, tone_hz=1000.0)
                else:
                    waveform = psk_encode(
                        message, modulation='qpsk' if mode.startswith('qpsk') else 'bpsk',
                        speed=63 if mode.endswith('63') else 31, tone_hz=1000.0)
                self.assertLessEqual(float(np.max(np.abs(waveform))), 0.55)
                got = decode(waveform, build_receiver(mode, 1000.0))
                self.assertEqual(got, message)

    def test_native_receiver_state_is_chunk_invariant(self):
        sample = psk_encode('TEST DE W1AW 73', modulation='bpsk', speed=31)
        a = build_receiver('psk31', 1000)
        b = build_receiver('psk31', 1000)
        self.assertEqual(WARNING.sub('', a.process(sample)),
                         decode(sample, b, step=973))
        self.assertFalse(a.decoder.afc_enabled)
        self.assertIn('rtty', NATIVE_RX_MODES)

    def test_native_session_stream_constructs_without_hardware(self):
        session = DigitalSession()
        session.start_stream(mode='rtty', tone_hz=1000)
        self.assertEqual(session.mode, 'rtty')
        self.assertEqual(session.status, 'running')
        session.stop()
        self.assertEqual(session.status, 'stopped')

    def test_tx_fails_closed_for_speaker_and_blackhole(self):
        fake_sd = types.SimpleNamespace(
            query_devices=lambda: [
                {'name':'MacBook Speakers','max_output_channels':2,'max_input_channels':0},
                {'name':'BlackHole 2ch','max_output_channels':2,'max_input_channels':2}],
            default=types.SimpleNamespace(device=(0,0)),
            check_output_settings=Mock())
        ptt = Mock()
        ptt.status.return_value = {'available':True}
        with patch.dict(sys.modules, {'sounddevice':fake_sd}):
            with self.assertRaisesRegex(RuntimeError, 'No IC-7300/USB Audio CODEC'):
                Transmitter(ptt).send('CQ', mode='psk31', tone_hz=1000,
                                      device_id=0, use_ptt=True)
        ptt.key.assert_not_called()
        fake_sd.check_output_settings.assert_not_called()

    def test_tx_detects_ambiguous_radio_audio(self):
        fake_sd = types.SimpleNamespace(
            query_devices=lambda: [
                {'name':'USB Audio CODEC A','max_output_channels':1,'max_input_channels':0},
                {'name':'USB Audio CODEC B','max_output_channels':1,'max_input_channels':0}],
            default=types.SimpleNamespace(device=(0,-1)))
        with self.assertRaisesRegex(RuntimeError, 'Multiple radio USB audio outputs'):
            preferred_tx_output(fake_sd)
        fake_sd.default.device=(0,1)
        self.assertEqual(preferred_tx_output(fake_sd), 1)

    def test_tx_preflights_before_key(self):
        ptt = Mock()
        ptt.status.return_value = {'available':True}
        fake_sd = types.SimpleNamespace(
            query_devices=lambda: [{'name':'USB Audio CODEC',
                'max_output_channels':2,'max_input_channels':1}],
            default=types.SimpleNamespace(device=(0,0)),
            check_output_settings=Mock(side_effect=RuntimeError('output unavailable')))
        with patch.dict(sys.modules, {'sounddevice':fake_sd}):
            with self.assertRaisesRegex(RuntimeError, 'output unavailable'):
                Transmitter(ptt).send('CQ 73', mode='rtty', tone_hz=1000, use_ptt=True)
        ptt.key.assert_not_called()

    def test_invalid_mode_and_tracking_policy(self):
        with self.assertRaises(ValueError):
            build_receiver('rtty', 1000, qpsk_tracking=True)
        with self.assertRaises(ValueError):
            build_receiver('psk31', 1000, qpsk_tracking=True)
        with self.assertRaises(ValueError):
            build_receiver('not-a-mode', 1000)


if __name__ == '__main__':
    unittest.main()
