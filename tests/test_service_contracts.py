"""Public service contracts: no HTTP server or audio hardware required."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "SSB_Speech_Lab_v4_2_0"
sys.path.insert(0, str(ROOT))

from ssb.suppression.cf import service as jobs
from ssb.suppression.cf.job import JOB
from ssb.radio import service as radio
from ssb.radio import if_audio
from ssb.radio.ic7300 import if_auto


class OfflineJobContracts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with JOB.lock:
            self._before = (JOB.selected, JOB.busy, JOB.status, JOB.error,
                            JOB.result, JOB.output_dir)
            JOB.selected, JOB.busy, JOB.status = None, False, 'Ready'
            JOB.error, JOB.result, JOB.output_dir = '', None, None

    def tearDown(self):
        with JOB.lock:
            (JOB.selected, JOB.busy, JOB.status, JOB.error, JOB.result,
             JOB.output_dir) = self._before

    def test_select_status_and_processing_are_atomic(self):
        src = Path(self.tmp.name) / 'source.wav'
        src.write_bytes(b'header')
        out = Path(self.tmp.name) / 'results'
        jobs.select_source(src)
        self.assertEqual(jobs.require_source(), src)
        self.assertEqual(jobs.snapshot()['selected'], str(src))
        claimed = jobs.begin_processing(out)
        self.assertEqual(claimed, src)
        with self.assertRaisesRegex(RuntimeError, 'Already processing'):
            jobs.begin_processing(out)
        with self.assertRaises(RuntimeError):
            jobs.select_source(src)
        with self.assertRaises(RuntimeError):
            jobs.ensure_selection_allowed()
        jobs.set_progress('Filtering')
        self.assertEqual(jobs.snapshot()['status'], 'Filtering')
        result = {'tracks': [{'file': 'clean.wav'}]}
        jobs.finish_processing(result=result)
        self.assertFalse(jobs.is_busy())
        self.assertEqual(jobs.track_path('clean.wav'), out / 'clean.wav')
        with self.assertRaises(FileNotFoundError):
            jobs.track_path('not-authorized.wav')
        snapshot = jobs.snapshot()
        snapshot['result']['tracks'].clear()
        self.assertEqual(len(jobs.snapshot()['result']['tracks']), 1)

    def test_recording_interlock_and_failure_recovery(self):
        src = Path(self.tmp.name) / 'source.wav'
        src.write_bytes(b'header')
        jobs.select_source(src)
        with self.assertRaisesRegex(RuntimeError, 'Stop recording'):
            jobs.begin_processing(Path(self.tmp.name) / 'results', recording_active=True)
        self.assertFalse(jobs.is_busy())
        jobs.begin_processing(Path(self.tmp.name) / 'results')
        jobs.finish_processing(error=RuntimeError('test failure'))
        self.assertFalse(jobs.is_busy())
        self.assertEqual(jobs.snapshot()['error'], 'test failure')
        self.assertEqual(jobs.snapshot()['status'], 'Processing failed')

    def test_unavailable_selection(self):
        with self.assertRaises(FileNotFoundError):
            jobs.require_source()

    def test_if_facade_identity(self):
        self.assertIs(if_audio.identify_wav, if_auto.identify_wav)
        self.assertIs(if_audio.demodulate_if_48k_to_16k, if_auto.demodulate_if_48k_to_16k)

    def test_radio_ptt_interface(self):
        self.assertTrue(callable(radio.ptt_controller().status))
        self.assertTrue(callable(radio.ptt_controller().key))
        self.assertIsInstance(radio.can_start_flrig(), bool)


if __name__ == '__main__':
    unittest.main()
