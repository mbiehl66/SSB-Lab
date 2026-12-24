"""IC-7300 meter regression: no radio hardware required."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "civ", Path(__file__).resolve().parents[1] /
    "app/SSB_Speech_Lab_v4_2_0/ssb/radio/ic7300/civ.py")
civ = importlib.util.module_from_spec(spec)
spec.loader.exec_module(civ)


class MeterTests(unittest.TestCase):
    def radio(self, replies):
        radio = civ.CIV()
        calls = []
        def request(payload, *args):
            calls.append(tuple(payload))
            value = replies.get(tuple(payload))
            return [] if value is None else [bytes([0xe0, 0x94] + payload + value)]
        radio.request = request
        return radio, calls

    def test_rx(self):
        radio, calls = self.radio({(0x1c, 0): [0], (0x15, 2): [2, 0x41]})
        m = radio.get_display_meters()
        self.assertEqual((m['s'], m['over_s9']), (9, 60))
        self.assertIsNone(m['alc_pct'])
        self.assertIsNone(m['swr'])
        self.assertEqual(calls, [(0x1c, 0), (0x15, 2)])

    def test_tx(self):
        radio, calls = self.radio({(0x1c, 0): [1], (0x15, 0x13): [1, 0x20],
                                   (0x15, 0x14): [1, 0x30], (0x15, 0x12): [0, 0x48]})
        m = radio.get_display_meters()
        self.assertEqual((m['alc_pct'], m['comp_db']), (100, 15))
        self.assertIsNone(m['s'])
        self.assertEqual(m['swr'], 1.5)
        self.assertEqual(calls, [(0x1c, 0), (0x15, 0x13), (0x15, 0x14), (0x15, 0x12)])

    def test_bad_and_missing(self):
        radio, _ = self.radio({(0x1c, 0): [1], (0x15, 0x13): [0, 0xfa]})
        m = radio.get_display_meters()
        self.assertIsNone(m['alc_pct'])
        self.assertIsNone(m['comp_db'])
        radio, _ = self.radio({})
        self.assertIsNone(radio.get_display_meters()['s'])

    def test_s9(self):
        radio, _ = self.radio({(0x15, 2): [1, 0x20]})
        self.assertEqual(radio.get_meter()['s'], 9)
        self.assertEqual(radio.get_meter()['over_s9'], 0)

    def test_unknown_tx_preserves_receive_query(self):
        radio, calls = self.radio({(0x15, 2): [0, 0]})
        m = radio.get_display_meters()
        self.assertEqual(m['s'], 0)
        self.assertIsNone(m['tx'])
        self.assertIsNone(m['swr'])
        self.assertEqual(calls, [(0x1c, 0), (0x15, 2)])


class ReceiverControlTests(unittest.TestCase):
    def test_read(self):
        radio = civ.CIV()
        replies = {(0x14, 2): [2, 0x55], (0x14, 3): [1, 0x28], (0x16, 2): [2], (0x11,): [0x20]}
        radio.request = lambda payload, *args: [
            bytes([0xe0, 0x94] + payload + replies[tuple(payload)])]
        self.assertEqual(radio.get_rx_controls(),
                         {'rf_gain': 255, 'squelch': 128, 'preamp': 2, 'att': True})

    def test_read_rejects_echo_and_bad_values(self):
        radio = civ.CIV()
        replies = {(0x14, 2): [0, 0xfa], (0x14, 3): [2, 0x56], (0x16, 2): [3], (0x11,): [0x10]}
        radio.request = lambda payload, *args: [
            bytes([0x94, 0xe0] + payload),
            bytes([0xe0, 0x94] + payload + replies[tuple(payload)])]
        self.assertEqual(radio.get_rx_controls(),
                         {'rf_gain': None, 'squelch': None, 'preamp': None, 'att': None})

    def test_writes(self):
        radio = civ.CIV()
        calls = []
        def request(payload, *args):
            calls.append(payload)
            return [bytes([0xe0, 0x94, 0xfb])]
        radio.request = request
        for value in (0, 9, 10, 99, 100, 255):
            self.assertTrue(radio.set_rx_control('rf_gain', value))
        self.assertEqual(calls, [[0x14, 2, 0, 0], [0x14, 2, 0, 0x09],
                                 [0x14, 2, 0, 0x10], [0x14, 2, 0, 0x99],
                                 [0x14, 2, 1, 0], [0x14, 2, 2, 0x55]])
        calls.clear()
        self.assertTrue(radio.set_rx_control('squelch', 255))
        self.assertTrue(radio.set_rx_control('preamp', 2))
        self.assertTrue(radio.set_rx_control('att', True))
        self.assertTrue(radio.set_rx_control('att', False))
        self.assertEqual(calls, [[0x14, 3, 2, 0x55], [0x16, 2, 2],
                                 [0x11, 0x20], [0x11, 0]])
        for name, value in [('rf_gain', 256), ('rf_gain', True), ('rf_gain', -1), ('squelch', 256), ('preamp', 3), ('att', 1), ('other', 0)]:
            with self.assertRaises(ValueError):
                radio.set_rx_control(name, value)
        radio.request = lambda *args: [bytes([0xe0, 0x94, 0xfa])]
        self.assertFalse(radio.set_rx_control('preamp', 1))


class CombinedRfSqlTests(unittest.TestCase):
    def test_positions_and_write_order(self):
        radio = civ.CIV()
        calls = []
        radio.set_rx_control = lambda name, value: calls.append((name, value)) or True
        for position, expected in (
            (-255, [('squelch', 0), ('rf_gain', 0)]),
            (-128, [('squelch', 0), ('rf_gain', 127)]),
            (0, [('squelch', 0), ('rf_gain', 255)]),
            (128, [('rf_gain', 255), ('squelch', 128)]),
            (255, [('rf_gain', 255), ('squelch', 255)]),
        ):
            calls.clear()
            self.assertTrue(radio.set_rf_sql(position))
            self.assertEqual(calls, expected)

    def test_invalid_and_failed_write(self):
        radio = civ.CIV()
        calls = []
        radio.set_rx_control = lambda name, value: calls.append((name, value)) or False
        for value in (-256, 256, True, 1.5, None):
            with self.assertRaises(ValueError):
                radio.set_rf_sql(value)
        self.assertEqual(calls, [])
        self.assertFalse(radio.set_rf_sql(100))
        self.assertEqual(calls, [('rf_gain', 255)])


class ReceiverGainModeTests(unittest.TestCase):
    def test_gain_modes(self):
        radio = civ.CIV()
        calls = []
        radio.set_rx_control = lambda name, value: calls.append((name, value)) or True
        for mode, expected in (
            ('off', [('att', False), ('preamp', 0)]),
            ('pre1', [('att', False), ('preamp', 1)]),
            ('pre2', [('att', False), ('preamp', 2)]),
            ('att', [('preamp', 0), ('att', True)]),
        ):
            calls.clear()
            self.assertTrue(radio.set_rx_gain_mode(mode))
            self.assertEqual(calls, expected)
        with self.assertRaises(ValueError):
            radio.set_rx_gain_mode('invalid')

    def test_first_write_failure_does_not_enable_opposing_stage(self):
        radio = civ.CIV()
        calls = []
        radio.set_rx_control = lambda name, value: calls.append((name, value)) or False
        self.assertFalse(radio.set_rx_gain_mode('att'))
        self.assertEqual(calls, [('preamp', 0)])
        calls.clear()
        self.assertFalse(radio.set_rx_gain_mode('pre2'))
        self.assertEqual(calls, [('att', False)])


class SWRFreshnessTests(unittest.TestCase):
    def test_timeout_does_not_return_old_sample(self):
        radio = civ.CIV()
        radio.request = lambda *args: [bytes([0xe0, 0x94, 0x15, 0x12, 0, 0x48])]
        self.assertEqual(radio.get_swr(), 1.5)
        radio.request = lambda *args: []
        self.assertIsNone(radio.get_swr())


if __name__ == '__main__':
    unittest.main()
