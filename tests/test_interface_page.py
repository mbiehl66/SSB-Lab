"""The served page must contain every interface source exactly once."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

APP = Path(__file__).resolve().parents[1] / 'app/SSB_Speech_Lab_v4_2_0'
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
from ssb import config
from ssb.interface.assemble import assemble_page


class InterfacePageTest(unittest.TestCase):
    def test_every_source_is_included_once(self):
        page = assemble_page()
        self.assertNotIn(b'@include', page)
        sources = [p for p in (config.INTERFACE_DIR / 'page').iterdir() if p.is_file()]
        self.assertTrue(sources)
        for source in sources:
            with self.subTest(source=source.name):
                self.assertEqual(page.count(source.read_bytes()), 1)

    def test_filter_change_makes_open_pages_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder)
            blanker = app / 'ssb/interference/noise_blanking.js'
            page = app / 'ssb/interface/interface.html'
            for path in (blanker, page):
                path.parent.mkdir(parents=True)
                path.touch()
                os.utime(path, (1000, 1000))
            with mock.patch.object(config, 'APP_DIR', app), \
                    mock.patch.object(config, 'WORKLET_DIR', app / 'worklets'):
                self.assertEqual(config.ui_build(), 1000)
                os.utime(blanker, (2000, 2000))
                self.assertEqual(config.ui_build(), 2000)


if __name__ == '__main__':
    unittest.main()
