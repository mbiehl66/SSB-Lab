"""Hamlib is installed by the operator; the app finds it and any radio profile."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1] / 'app' / 'SSB_Speech_Lab_v4_2_0'
sys.path.insert(0, str(APP))
sys.path.insert(0, str(APP.parents[1] / 'tools' / 'distribution'))

import release_update
from ssb.radio import hamlib, ownership


class HamlibSetupTest(unittest.TestCase):
    def test_operator_profiles(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(hamlib, 'USER_PROFILE_DIR', Path(folder)):
            Path(folder, 'FT891.json').write_text('{"name": "Yaesu FT-891", "model": 1036}')
            Path(folder, 'kx3.json').write_text('{"name": "My KX3", "model": 2045, "baud": 4800}')
            Path(folder, 'civ.json').write_text('{"model": 1}')
            Path(folder, 'broken.json').write_text('{')
            rig = hamlib.HamlibRig()
            found = {p['profile']: p for p in rig.profiles()}
            self.assertEqual(set(found), {'ic7300', 'kx2', 'kx3', 'ft891', 'broken'})
            self.assertEqual((found['ft891']['model'], found['ft891']['baud']), (1036, 38400))
            self.assertEqual(found['kx3']['baud'], 4800)
            with self.assertRaisesRegex(hamlib.HamlibError, 'broken.json'):
                rig.profile('broken')

    def test_missing_hamlib_leaves_the_current_radio_connected(self):
        with mock.patch.object(hamlib.HamlibRig, '_binary', return_value=None), \
                mock.patch.object(ownership.config, 'save_settings') as save, \
                mock.patch.object(ownership.CIV, 'close') as close:
            with self.assertRaisesRegex(hamlib.HamlibError, 'Set up Hamlib'):
                ownership.set_radio_owner('kx3', '/dev/null')
            for owner in ('unknown', 'auto', ''):
                with self.assertRaises((hamlib.HamlibError, ValueError)):
                    ownership.set_radio_owner(owner)
            save.assert_not_called()
            close.assert_not_called()

    @unittest.skipIf(os.name == 'nt', 'uses a POSIX executable')
    def test_finds_hamlib_outside_path(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(hamlib, 'PROGRAM_DIRS', [Path(folder)]), \
                mock.patch.object(hamlib.shutil, 'which', return_value=None):
            program = Path(folder, 'rigctld')
            program.touch(mode=0o755)
            self.assertEqual(hamlib.HamlibRig._binary('rigctld'), str(program))

    def test_mac_update_keeps_existing_hamlib_and_can_roll_back(self):
        required = {name: b'x' for name in release_update.REQUIRED}
        required['build_worklets.py'] = b''
        program = 'hamlib/bin/darwin-arm64/rigctld'

        def bundle(path, build, files):
            manifest = {'schema': 1, 'version': '1', 'build': build, 'commit': build, 'files': {
                n: {'sha256': release_update.digest(d), 'mode': 0o644} for n, d in files.items()}}
            release_update.write_bundle(path, manifest, files)
            return manifest

        with tempfile.TemporaryDirectory() as td, mock.patch('sys.stdout'):
            root = Path(td).resolve() / 'app'
            root.mkdir()
            old = {**required, program: b'hamlib', 'old.py': b'old'}
            manifest = bundle(Path(td) / 'old.zip', 'old', old)
            release_update.install_files(root, {'files': {}}, manifest, old)
            bundle(Path(td) / 'new.zip', 'new', required)
            with mock.patch.object(release_update.sys, 'platform', 'darwin'):
                release_update.apply(root, Path(td) / 'new.zip')
                self.assertEqual((root / program).read_bytes(), b'hamlib')
                self.assertFalse((root / 'old.py').exists())
                self.assertNotIn(program, json.loads((root / 'RELEASE.json').read_text())['files'])
                release_update.rollback(root)
            self.assertEqual((root / 'old.py').read_bytes(), b'old')
            self.assertEqual((root / program).read_bytes(), b'hamlib')


if __name__ == '__main__':
    unittest.main()
