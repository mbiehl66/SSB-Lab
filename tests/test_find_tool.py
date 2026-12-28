"""Companion applications must be found without an Applications/Media folder."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

APP = Path(__file__).resolve().parents[1] / 'app/SSB_Speech_Lab_v4_2_0'
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
from ssb.support import tools


class FindToolTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.media = Path(folder.name) / 'Applications/Media'  # not created
        self.apps = Path(folder.name) / 'Applications'
        for patch in (mock.patch.object(tools, 'APP_FOLDERS', (self.media, self.apps)),
                      mock.patch.object(tools.shutil, 'which', return_value=None)):
            patch.start()
            self.addCleanup(patch.stop)

    def add(self, folder, bundle, program):
        path = folder / bundle / 'Contents/MacOS' / program
        path.parent.mkdir(parents=True)
        path.touch()
        return str(path)

    def test_newest_version_in_applications(self):
        self.add(self.apps, 'flrig.app', 'flrig')
        self.add(self.apps, 'flrig-2.0.9.app', 'flrig')
        newest = self.add(self.apps, 'flrig-2.0.12.app', 'flrig')
        self.assertEqual(tools.find_tool('flrig'), newest)

    def test_media_folder_still_comes_first(self):
        self.add(self.apps, 'fldigi-4.2.13.app', 'fldigi')
        media = self.add(self.media, 'fldigi-4.2.06.app', 'fldigi')
        self.assertEqual(tools.find_tool('fldigi'), media)

    def test_other_names(self):
        wsjtx = self.add(self.apps, 'WSJT-X.app', 'wsjtx')
        js8call = self.add(self.apps, 'JS8Call.app', 'JS8Call')
        self.assertEqual(Path(tools.find_tool('wsjtx')), Path(wsjtx))
        self.assertTrue(Path(tools.find_tool('js8call')).samefile(js8call))

    def test_missing(self):
        self.assertIsNone(tools.find_tool('flrig'))
        self.assertIsNone(tools.find_tool('multimon-ng-missing'))


if __name__ == '__main__':
    unittest.main()
