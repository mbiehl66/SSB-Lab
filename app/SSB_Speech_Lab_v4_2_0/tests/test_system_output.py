import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ssb.audio import system_output as so


def report(default):
    names = ['MacBook Pro Microphone', 'MacBook Pro Speakers', 'USB Audio CODEC ']
    items = [{'_name': n, **({'coreaudio_default_audio_output_device': 'spaudio_yes'} if n == default else {})}
             for n in names]
    return {'SPAudioDataType': [{'_items': items, '_name': 'coreaudio_device'}]}


class SystemOutputTest(unittest.TestCase):
    def check(self, stdout):
        done = subprocess.CompletedProcess([], 0, stdout=stdout)
        with mock.patch.object(so.sys, 'platform', 'darwin'), \
                mock.patch.object(so.subprocess, 'run', return_value=done):
            return so.system_output()

    def test_radio_selected_as_output(self):
        self.assertEqual(self.check(json.dumps(report('USB Audio CODEC '))),
                         {'name': 'USB Audio CODEC', 'radio': True})

    def test_speakers_selected_as_output(self):
        self.assertEqual(self.check(json.dumps(report('MacBook Pro Speakers'))),
                         {'name': 'MacBook Pro Speakers', 'radio': False})

    def test_unreadable_report_gives_no_warning(self):
        for text in ('', '{}', 'not json'):
            self.assertEqual(self.check(text), {'name': '', 'radio': False})

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS only')
    def test_real_macos_report(self):
        out = subprocess.run(['/usr/sbin/system_profiler', '-json', 'SPAudioDataType'],
                             capture_output=True, timeout=30, check=True).stdout
        self.assertIsInstance(so.default_output_name(json.loads(out)), str)


if __name__ == '__main__':
    unittest.main()
