"""Test Catalina dependency selection without requiring a Mac."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1]/'app/SSB_Speech_Lab_v4_2_0/bootstrap_environment.py'
spec = importlib.util.spec_from_file_location('bootstrap_environment', PATH)
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


class CatalinaTests(unittest.TestCase):
    def test_platform_selection(self):
        for system, version, machine, expected in (
            ('darwin', '10.15.7', 'x86_64', True),
            ('darwin', '13.0', 'x86_64', False),
            ('darwin', '14.0', 'arm64', False),
            ('linux', '', 'x86_64', False),
        ):
            with self.subTest(system=system, version=version, machine=machine), \
                 patch.object(bootstrap.sys, 'platform', system), \
                 patch.object(bootstrap.platform, 'mac_ver', return_value=(version, (), '')), \
                 patch.object(bootstrap.platform, 'machine', return_value=machine):
                self.assertEqual(bootstrap.catalina_intel(), expected)

    def test_wheels_checked_before_install(self):
        with patch.object(bootstrap, 'python_is_local', return_value=True), \
             patch.object(bootstrap, 'catalina_intel', return_value=True), \
             patch.object(bootstrap, 'run') as run:
            bootstrap.install_requirements(bootstrap.CORE_REQ)
            calls = [call.args for call in run.call_args_list]
            self.assertEqual(calls[0][3], 'download')
            self.assertIn('--only-binary=:all:', calls[0])
            self.assertIn('onnxruntime==1.16.3', calls[0])
            self.assertEqual(calls[1][3], 'install')
            self.assertIn('--no-index', calls[1])
            self.assertEqual(calls[2][1], '-c')

    def test_failed_download_does_not_install(self):
        with patch.object(bootstrap, 'python_is_local', return_value=True), \
             patch.object(bootstrap, 'catalina_intel', return_value=True), \
             patch.object(bootstrap, 'run', side_effect=RuntimeError('download failed')) as run:
            with self.assertRaises(RuntimeError):
                bootstrap.install_requirements(bootstrap.CORE_REQ)
            self.assertEqual(run.call_count, 1)


if __name__ == '__main__':
    unittest.main()
